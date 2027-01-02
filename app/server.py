from __future__ import annotations

import asyncio
import fcntl
import json
import os
import pty
import shutil
import struct
import subprocess
import termios
import threading
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import backends

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "app" / "static"
STATE_DIR = ROOT / ".state"
STATE_FILE = STATE_DIR / "exam.json"
ACTIVE_FILE = STATE_DIR / "active-lab.txt"
SETUP_FILE = STATE_DIR / "setup.json"
LABS_FILE = ROOT / "data" / "labs.json"
DEFAULT_LAB = "ckad"
TOTAL = 17

LAB_FILES = {
    "ckad": ROOT / "data" / "scenarios.json",
    "ckadb": ROOT / "data" / "ckadb" / "scenarios.json",
    "cka": ROOT / "data" / "cka" / "scenarios.json",
    "ckab": ROOT / "data" / "ckab" / "scenarios.json",
    "cks": ROOT / "data" / "cks" / "scenarios.json",
    "cksb": ROOT / "data" / "cksb" / "scenarios.json",
}
VALIDATOR_PATHS = {
    "ckad": "/lab/app/validators.py",
    "ckadb": "/lab/app/ckadb_validators.py",
    "cka": "/lab/app/cka_validators.py",
    "ckab": "/lab/app/ckab_validators.py",
    "cks": "/lab/app/cks_validators.py",
    "cksb": "/lab/app/cksb_validators.py",
}
SEED_PATHS = {
    "ckad": "/lab/setup/seed-lab.sh",
    "ckadb": "/lab/setup/ckadb-seed.sh",
    "cka": "/lab/setup/cka-seed.sh",
    "ckab": "/lab/setup/ckab-seed.sh",
    "cks": "/lab/setup/cks-seed.sh",
    "cksb": "/lab/setup/cksb-seed.sh",
}

app = FastAPI(title="K8s Learning Labs", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


_state_lock = threading.Lock()
_transition_lock = threading.Lock()


def lab_defs() -> list[dict[str, Any]]:
    return json.loads(LABS_FILE.read_text()).get("labs", [])


def lab_def(lab_id: str) -> dict[str, Any] | None:
    return next((item for item in lab_defs() if item.get("id") == lab_id), None)


def get_active_lab() -> str:
    try:
        value = ACTIVE_FILE.read_text().strip()
        if value in LAB_FILES:
            return value
    except OSError:
        pass
    # Upgrade path for an existing install whose active lab was last set in the VM.
    try:
        proc = vm_run(["cat", "/opt/k8s-learning-lab/active-lab"], timeout=5)
        value = proc.stdout.strip()
        if proc.returncode == 0 and value in LAB_FILES:
            set_active_lab(value)
            return value
    except Exception:
        pass
    return DEFAULT_LAB


def set_active_lab(lab_id: str) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    ACTIVE_FILE.write_text(lab_id + "\n")


def read_scenarios(lab_id: str) -> dict[str, Any]:
    path = LAB_FILES.get(lab_id)
    if path is None or not path.exists():
        raise FileNotFoundError(f"scenario catalogue missing for {lab_id}")
    return json.loads(path.read_text())


def require_lab(lab_id: str) -> dict[str, Any]:
    definition = lab_def(lab_id)
    if definition is None:
        raise HTTPException(status_code=404, detail="Unknown lab")
    return definition


def require_active(lab_id: str) -> dict[str, Any]:
    definition = require_lab(lab_id)
    if get_active_lab() != lab_id:
        raise HTTPException(status_code=409, detail=(
            f"{lab_id.upper()} is not the active lab. Choose it from the lab launcher to switch."
        ))
    return definition


# --------------------------------------------------------------------------- VM helpers
_backends: dict[str, Any] = {}


def get_backend() -> Any:
    """Return the cached VM backend for this process (lima or openshift)."""
    name = backends.platform_name()
    if name not in _backends:
        _backends[name] = backends.make_backend(name)
    return _backends[name]


def vm_run(args: list[str], timeout: int = 60, sudo: bool = False) -> subprocess.CompletedProcess:
    """Run a command as the default candidate user inside the lab VM."""
    return get_backend().run(args, timeout=timeout, sudo=sudo)


def terminal_command() -> list[str]:
    """A dedicated SSH connection per terminal, avoiding shared ControlMaster."""
    return get_backend().terminal_command()


def vm_state() -> str:
    return get_backend().state()


def vm_exists() -> bool:
    return get_backend().exists()


def vm_stop(timeout: int = 300) -> None:
    get_backend().stop(timeout=timeout)


def vm_delete(timeout: int = 300) -> None:
    get_backend().delete(timeout=timeout)


def read_setup_status() -> dict[str, Any] | None:
    try:
        value = json.loads(SETUP_FILE.read_text())
        return value if isinstance(value, dict) else None
    except Exception:
        return None


def stop_xfce_tunnel() -> None:
    """Close the host-side SSH forward used by the embedded noVNC desktop."""
    try:
        get_backend().close_desktop_tunnel()
    except Exception:
        pass


def start_vm_and_wait() -> None:
    """Create/boot the VM (and, on Lima, the web UI) and wait for the lab."""
    try:
        get_backend().ensure_running(timeout=1800)
    except backends.BackendTimeout as exc:
        raise HTTPException(status_code=504, detail=str(exc))
    except backends.BackendError as exc:
        raise HTTPException(status_code=500, detail=str(exc)[-2000:])
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="Starting the lab VM timed out after 15 minutes")


# --------------------------------------------------------------------------- exam state
def now_ms() -> int:
    return int(time.time() * 1000)


def default_state() -> dict[str, Any]:
    now = now_ms()
    return {
        "startedAt": now,
        "elapsedMs": 0,
        "runningSince": now,
        "paused": False,
        "finished": False,
        "stopped": False,
        "flagged": [],
        "results": {},
    }


def load_state() -> dict[str, Any]:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    if not STATE_FILE.exists():
        state = default_state()
        STATE_FILE.write_text(json.dumps(state, indent=2) + "\n")
        return state
    try:
        state = json.loads(STATE_FILE.read_text())
        if not isinstance(state, dict) or "startedAt" not in state:
            raise ValueError("bad state")
        return state
    except Exception:
        state = default_state()
        STATE_FILE.write_text(json.dumps(state, indent=2) + "\n")
        return state


def save_state(state: dict[str, Any]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2) + "\n")
    tmp.replace(STATE_FILE)


def elapsed_ms(state: dict[str, Any]) -> int:
    elapsed = int(state.get("elapsedMs", 0))
    running_since = state.get("runningSince")
    if running_since:
        elapsed += max(0, now_ms() - int(running_since))
    return elapsed


def public_state(state: dict[str, Any], lab_id: str | None = None) -> dict[str, Any]:
    out = {
        "lab": lab_id or get_active_lab(),
        "startedAt": state["startedAt"],
        "paused": bool(state.get("paused")),
        "finished": bool(state.get("finished")),
        "stopped": bool(state.get("stopped")),
        "flagged": list(state.get("flagged", [])),
        "results": state.get("results", {}),
        "total": TOTAL,
        "elapsedMs": elapsed_ms(state),
    }
    return out


def parse_validator(stdout: str, stderr: str) -> dict[str, Any]:
    lines = [line.strip() for line in stdout.splitlines() if line.strip()]
    payload = None
    for line in reversed(lines):
        try:
            candidate = json.loads(line)
            if isinstance(candidate, dict) and "checks" in candidate:
                payload = candidate
                break
        except json.JSONDecodeError:
            continue
    if payload is None:
        return {
            "passed": False,
            "checks": [{"ok": False, "name": "VM validator did not return JSON",
                        "detail": (stderr or stdout or "no output").strip()[-500:]}],
            "summary": "Could not run the validator",
            "checkedAt": now_ms(),
        }
    payload.setdefault("passed", False)
    payload.setdefault("summary", "")
    payload["checkedAt"] = now_ms()
    return payload


def run_validator(lab_id: str, number: int) -> dict[str, Any]:
    started = time.time()
    try:
        proc = vm_run(["/usr/bin/python3", VALIDATOR_PATHS[lab_id], str(number)], timeout=120)
        result = parse_validator(proc.stdout, proc.stderr)
        result["durationMs"] = int((time.time() - started) * 1000)
        return result
    except subprocess.TimeoutExpired:
        return {
            "passed": False,
            "checks": [{"ok": False, "name": "Validator timed out", "detail": "The VM did not answer within 120 seconds."}],
            "summary": "Validator timed out",
            "checkedAt": now_ms(),
        }
    except Exception as exc:
        return {
            "passed": False,
            "checks": [{"ok": False, "name": "Could not reach the VM", "detail": f"{type(exc).__name__}: {exc}"}],
            "summary": "VM unavailable",
            "checkedAt": now_ms(),
        }


def run_seed(lab_id: str) -> subprocess.CompletedProcess:
    return vm_run(["bash", SEED_PATHS[lab_id], "--reset"], timeout=900, sudo=True)


def activate_lab(lab_id: str) -> dict[str, Any]:
    require_lab(lab_id)
    if get_active_lab() == lab_id and vm_state() == "running":
        with _state_lock:
            return {"ok": True, "lab": lab_id, "already_active": True, "state": public_state(load_state(), lab_id)}
    with _transition_lock:
        if get_active_lab() == lab_id and vm_state() == "running":
            with _state_lock:
                return {"ok": True, "lab": lab_id, "already_active": True, "state": public_state(load_state(), lab_id)}
        missing_at_start = not vm_exists()
        if vm_state() != "running":
            start_vm_and_wait()
        if get_active_lab() == lab_id and not missing_at_start:
            # We stopped this lab from the launcher: boot the VM and continue
            # the preserved session without reseeding or clearing the score.
            with _state_lock:
                state = load_state()
                state["stopped"] = False
                if (not state.get("paused") and not state.get("finished")
                        and not state.get("runningSince")):
                    state["runningSince"] = now_ms()
                save_state(state)
                public = public_state(state, lab_id)
            return {"ok": True, "lab": lab_id, "already_active": False, "resumed": True, "state": public}
        try:
            proc = run_seed(lab_id)
        except subprocess.TimeoutExpired:
            raise HTTPException(status_code=504, detail="Starting the lab timed out after 15 minutes")
        if proc.returncode != 0:
            raise HTTPException(status_code=500, detail=(proc.stderr or proc.stdout)[-2000:])
        with _state_lock:
            state = default_state()
            save_state(state)
            set_active_lab(lab_id)
            public = public_state(state, lab_id)
        return {"ok": True, "lab": lab_id, "already_active": False, "state": public,
                "output": (proc.stdout or "")[-1200:]}


# --------------------------------------------------------------------------- pages and labs
@app.get("/")
def home() -> FileResponse:
    return FileResponse(STATIC / "home.html")


@app.get("/lab/{lab_id}")
def lab_page(lab_id: str) -> Any:
    require_lab(lab_id)
    if get_active_lab() != lab_id:
        return RedirectResponse(url=f"/?select={lab_id}", status_code=307)
    return FileResponse(STATIC / "index.html")


@app.get("/desktop")
def desktop_page() -> FileResponse:
    return FileResponse(STATIC / "desktop.html")


@app.get("/api/labs")
def labs_index() -> dict[str, Any]:
    active = get_active_lab()
    vm = vm_state()
    running = vm == "running"
    exists = vm_exists()
    setup = read_setup_status()
    building = bool(setup and setup.get("state") in ("starting", "provisioning"))
    with _state_lock:
        if STATE_FILE.exists() or (running and not building):
            state = load_state()
            # A manual `./lab.sh up` after a Stop should also unfreeze the timer.
            if running and state.get("stopped"):
                state["stopped"] = False
                if (not state.get("paused") and not state.get("finished")
                        and not state.get("runningSince")):
                    state["runningSince"] = now_ms()
                save_state(state)
        else:
            # Do not start/save an exam timer just because a build page or an
            # unbuilt launcher was viewed.
            state = default_state()
            state["runningSince"] = None
            state["paused"] = True
    results = state.get("results", {}) or {}
    passed = sum(1 for r in results.values() if r.get("passed"))
    output: list[dict[str, Any]] = []
    for definition in lab_defs():
        item = {k: v for k, v in definition.items() if k != "scenarioFile"}
        try:
            scenarios = read_scenarios(definition["id"])
            item["scenarios"] = len(scenarios.get("scenarios", []))
            item["timeLimitMinutes"] = scenarios.get("meta", {}).get("timeLimitMinutes", 120)
        except Exception:
            item["scenarios"] = TOTAL
            item["timeLimitMinutes"] = 120
        item["active"] = definition["id"] == active
        if item["active"]:
            points_earned = round(sum(float(r.get("pointsEarned") or 0) for r in results.values() if isinstance(r, dict)), 2)
            points_possible = float(sum(1 for _ in range(TOTAL)))
            item["progress"] = {
                "passed": passed,
                "checked": len(results),
                "pointsEarned": points_earned,
                "pointsPossible": points_possible,
                "elapsedMs": elapsed_ms(state),
                "flagged": len(state.get("flagged", [])),
                "paused": bool(state.get("paused")),
                "finished": bool(state.get("finished")),
                "stopped": (not running),
            }
        output.append(item)
    return {
        "labs": output, "active": active, "vmState": vm, "vmRunning": running,
        "vmExists": exists, "setup": setup, "platform": backends.platform_name(),
    }


@app.get("/api/labs/{lab_id}/scenarios")
def lab_scenarios(lab_id: str) -> Any:
    require_lab(lab_id)
    try:
        return read_scenarios(lab_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


def _stream_json(work) -> StreamingResponse:
    """Run a blocking request off-thread while padding the body with whitespace.

    The OpenShift router drops an idle POST after ~30 seconds.  A lab switch,
    reset, VM stop or check-all can take minutes, so the response starts
    immediately with spaces (valid JSON padding) and emits another space every
    10 seconds until ``work`` returns.  The browser's ``response.json()`` still
    parses the final activation payload.
    """
    box: dict[str, Any] = {}

    def worker() -> None:
        try:
            box["result"] = work()
        except HTTPException as exc:
            box["error"] = exc.detail
        except Exception as exc:  # surface a readable payload instead of a dropped stream
            box["error"] = f"{type(exc).__name__}: {exc}"

    def body():
        thread = threading.Thread(target=worker, name="lab-request", daemon=True)
        thread.start()
        yield " "
        while thread.is_alive():
            thread.join(10)
            if thread.is_alive():
                yield " "
        if "result" in box:
            yield json.dumps(box["result"])
        else:
            detail = str(box.get("error") or "request failed")[-2000:]
            yield json.dumps({"ok": False, "detail": detail})

    return StreamingResponse(body(), media_type="application/json")


@app.post("/api/labs/{lab_id}/activate")
def lab_activate(lab_id: str) -> Any:
    if get_backend().name == "openshift":
        require_lab(lab_id)  # keep the 404 before the stream starts
        return _stream_json(lambda: activate_lab(lab_id))
    return activate_lab(lab_id)


def _lab_stop_sync(lab_id: str) -> dict[str, Any]:
    """Shut down the shared lab VM while preserving its disk, score and timer."""
    require_active(lab_id)
    with _transition_lock:
        # A switch may have completed while this request waited for the lock.
        # Re-check so a stale Stop can never stop the newly selected lab.
        require_active(lab_id)
        if vm_state() != "stopped":
            try:
                vm_stop(timeout=300)
            except backends.BackendTimeout:
                raise HTTPException(status_code=504, detail="Stopping the lab VM timed out")
            except backends.BackendError as exc:
                raise HTTPException(status_code=500, detail=str(exc)[-1000:])
        with _state_lock:
            state = load_state()
            running_since = state.get("runningSince")
            if running_since:
                state["elapsedMs"] = int(state.get("elapsedMs", 0)) + max(0, now_ms() - int(running_since))
                state["runningSince"] = None
            state["stopped"] = True
            save_state(state)
            public = public_state(state, lab_id)
        stop_xfce_tunnel()
        return {"ok": True, "lab": lab_id, "state": public, "vmState": vm_state()}


@app.post("/api/labs/{lab_id}/stop")
def lab_stop(lab_id: str) -> Any:
    if get_backend().name == "openshift":
        return _stream_json(lambda: _lab_stop_sync(lab_id))
    return _lab_stop_sync(lab_id)


def _lab_destroy_sync(lab_id: str) -> dict[str, Any]:
    """Delete the current lab VM but keep this launcher running for a redeploy."""
    require_active(lab_id)
    with _transition_lock:
        require_active(lab_id)
        if vm_exists():
            try:
                vm_delete(timeout=300)
            except backends.BackendTimeout:
                raise HTTPException(status_code=504, detail="Deleting the lab VM timed out")
            except backends.BackendError as exc:
                raise HTTPException(status_code=500, detail=str(exc)[-1000:])
        with _state_lock:
            for path in (STATE_FILE, SETUP_FILE):
                try:
                    path.unlink()
                except FileNotFoundError:
                    pass
        stop_xfce_tunnel()
        return {"ok": True, "lab": lab_id, "vmExists": vm_exists(), "vmState": vm_state()}


@app.post("/api/labs/{lab_id}/destroy")
def lab_destroy(lab_id: str) -> Any:
    if get_backend().name == "openshift":
        return _stream_json(lambda: _lab_destroy_sync(lab_id))
    return _lab_destroy_sync(lab_id)


# --------------------------------------------------------------------------- active lab exam API
def _state_for(lab_id: str) -> dict[str, Any]:
    require_active(lab_id)
    return load_state()


@app.get("/api/labs/{lab_id}/state")
def lab_state(lab_id: str) -> dict[str, Any]:
    with _state_lock:
        return public_state(_state_for(lab_id), lab_id)


@app.post("/api/labs/{lab_id}/exam/pause")
def lab_pause(lab_id: str) -> dict[str, Any]:
    with _state_lock:
        state = _state_for(lab_id)
        if not state.get("finished"):
            if state.get("paused"):
                state["paused"] = False
                state["runningSince"] = now_ms()
            else:
                running = state.get("runningSince")
                if running:
                    state["elapsedMs"] = int(state.get("elapsedMs", 0)) + max(0, now_ms() - int(running))
                state["runningSince"] = None
                state["paused"] = True
            save_state(state)
        return public_state(state, lab_id)


@app.post("/api/labs/{lab_id}/exam/finish")
def lab_finish(lab_id: str) -> dict[str, Any]:
    with _state_lock:
        state = _state_for(lab_id)
        if not state.get("finished"):
            if state.get("runningSince"):
                state["elapsedMs"] = int(state.get("elapsedMs", 0)) + max(0, now_ms() - int(state["runningSince"]))
            state["runningSince"] = None
            state["paused"] = False
            state["finished"] = True
            save_state(state)
        return public_state(state, lab_id)


@app.post("/api/labs/{lab_id}/exam/resume")
def lab_resume(lab_id: str) -> dict[str, Any]:
    with _state_lock:
        state = _state_for(lab_id)
        if not state.get("finished") and state.get("paused"):
            state["paused"] = False
            state["runningSince"] = now_ms()
            save_state(state)
        return public_state(state, lab_id)


class FlagBody(BaseModel):
    flagged: bool


@app.post("/api/labs/{lab_id}/exam/flag/{number}")
def lab_flag(lab_id: str, number: int, body: FlagBody) -> dict[str, Any]:
    if not 1 <= number <= TOTAL:
        raise HTTPException(status_code=404, detail="Unknown scenario")
    with _state_lock:
        state = _state_for(lab_id)
        flags = set(state.get("flagged", []))
        if body.flagged:
            flags.add(number)
        else:
            flags.discard(number)
        state["flagged"] = sorted(flags)
        save_state(state)
        return public_state(state, lab_id)


def _lab_check_sync(lab_id: str, number: int) -> dict[str, Any]:
    require_active(lab_id)
    if not 1 <= number <= TOTAL:
        raise HTTPException(status_code=404, detail="Unknown scenario")
    result = run_validator(lab_id, number)
    with _state_lock:
        state = load_state()
        state.setdefault("results", {})[str(number)] = result
        save_state(state)
    return result


@app.post("/api/labs/{lab_id}/check/{number}")
def lab_check(lab_id: str, number: int) -> Any:
    if get_backend().name == "openshift":
        return _stream_json(lambda: _lab_check_sync(lab_id, number))
    return _lab_check_sync(lab_id, number)


def _lab_check_all_sync(lab_id: str) -> dict[str, Any]:
    require_active(lab_id)
    results: dict[str, Any] = {}
    for number in range(1, TOTAL + 1):
        results[str(number)] = run_validator(lab_id, number)
    with _state_lock:
        state = load_state()
        state.setdefault("results", {}).update(results)
        save_state(state)
    passed = sum(1 for item in results.values() if item.get("passed"))
    earned = round(sum(float(item.get("pointsEarned") or 0) for item in results.values()), 2)
    return {"passed": passed, "total": TOTAL, "pointsEarned": earned, "pointsPossible": TOTAL, "results": results}


@app.post("/api/labs/{lab_id}/check-all")
def lab_check_all(lab_id: str) -> Any:
    if get_backend().name == "openshift":
        return _stream_json(lambda: _lab_check_all_sync(lab_id))
    return _lab_check_all_sync(lab_id)


def _lab_reset_sync(lab_id: str) -> dict[str, Any]:
    require_active(lab_id)
    with _transition_lock:
        require_active(lab_id)
        try:
            proc = run_seed(lab_id)
        except subprocess.TimeoutExpired:
            raise HTTPException(status_code=504, detail="Reset timed out after 15 minutes")
        if proc.returncode != 0:
            raise HTTPException(status_code=500, detail=(proc.stderr or proc.stdout)[-2000:])
        with _state_lock:
            state = default_state()
            save_state(state)
            public = public_state(state, lab_id)
        return {"ok": True, "lab": lab_id, "state": public, "output": (proc.stdout or "")[-1200:]}


# Compatibility aliases for the active lab. The browser uses lab-scoped routes.
@app.get("/api/scenarios")
def legacy_scenarios() -> Any:
    return lab_scenarios(get_active_lab())


@app.post("/api/labs/{lab_id}/reset")
def lab_reset(lab_id: str) -> Any:
    if get_backend().name == "openshift":
        return _stream_json(lambda: _lab_reset_sync(lab_id))
    return _lab_reset_sync(lab_id)


@app.get("/api/state")
def legacy_state() -> dict[str, Any]:
    return lab_state(get_active_lab())


@app.post("/api/exam/pause")
def legacy_pause() -> dict[str, Any]:
    return lab_pause(get_active_lab())


@app.post("/api/exam/resume")
def legacy_resume() -> dict[str, Any]:
    return lab_resume(get_active_lab())


@app.post("/api/exam/finish")
def legacy_finish() -> dict[str, Any]:
    return lab_finish(get_active_lab())


@app.post("/api/exam/flag/{number}")
def legacy_flag(number: int, body: FlagBody) -> dict[str, Any]:
    return lab_flag(get_active_lab(), number, body)


@app.post("/api/check/{number}")
def legacy_check(number: int) -> dict[str, Any]:
    return lab_check(get_active_lab(), number)


@app.post("/api/check-all")
def legacy_check_all() -> dict[str, Any]:
    return lab_check_all(get_active_lab())


@app.post("/api/reset")
def legacy_reset() -> dict[str, Any]:
    return lab_reset(get_active_lab())


# --------------------------------------------------------------------------- UI configuration
@app.get("/api/ui-config")
def ui_config() -> dict[str, Any]:
    """Platform facts the browser needs (where to load the real desktop from)."""
    try:
        novnc = get_backend().novnc_url()
    except Exception:
        novnc = ""
    return {"platform": backends.platform_name(), "novncUrl": novnc}


# --------------------------------------------------------------------------- infrastructure health
@app.get("/api/health")
def health() -> dict[str, Any]:
    vm = vm_state()
    if vm != "running":
        detail = (
            "No lab cluster exists. Deploy one from scratch."
            if vm == "absent"
            else ("The lab VM is stopped." if vm == "stopped" else "The lab VM state is unknown.")
        )
        return {
            "vm": vm, "cluster": "unavailable", "activeLab": get_active_lab(),
            "version": "", "nodes": [], "totalNodes": 0, "readyNodes": 0,
            "detail": detail,
        }
    setup = read_setup_status()
    if setup and setup.get("state") in ("starting", "provisioning"):
        return {
            "vm": "running", "cluster": "provisioning", "activeLab": get_active_lab(),
            "version": "", "nodes": [], "totalNodes": 0, "readyNodes": 0,
            "detail": setup.get("detail") or setup.get("title") or "Provisioning the lab cluster",
        }
    try:
        proc = vm_run(["kubectl", "get", "nodes", "-o", "json"], timeout=7)
        if proc.returncode != 0:
            return {"vm": "running", "cluster": "unavailable", "activeLab": get_active_lab(),
                    "detail": (proc.stderr or proc.stdout).strip()[-300:]}
        nodes = json.loads(proc.stdout).get("items", [])
        node_rows = []
        versions = []
        for node in nodes:
            meta = node.get("metadata", {})
            conditions = node.get("status", {}).get("conditions", [])
            ready = any(c.get("type") == "Ready" and c.get("status") == "True" for c in conditions)
            labels = meta.get("labels", {}) or {}
            node_rows.append({
                "name": meta.get("name"), "ready": ready,
                "version": node.get("status", {}).get("nodeInfo", {}).get("kubeletVersion", ""),
                "controlPlane": "node-role.kubernetes.io/control-plane" in labels,
            })
            versions.append(node.get("status", {}).get("nodeInfo", {}).get("kubeletVersion", ""))
        ready_count = sum(1 for n in node_rows if n["ready"])
        version = next((v for v in versions if v), "")
        return {
            "vm": "running",
            "cluster": "ready" if ready_count == len(nodes) and nodes else ("not-ready" if nodes else "unavailable"),
            "version": version, "node": node_rows[0]["name"] if node_rows else None,
            "nodes": node_rows, "totalNodes": len(node_rows), "readyNodes": ready_count,
            "activeLab": get_active_lab(),
            "detail": "Kubernetes API reachable",
        }
    except subprocess.TimeoutExpired:
        return {"vm": "unknown", "cluster": "unavailable", "detail": "VM is not answering", "activeLab": get_active_lab()}
    except Exception as exc:
        return {"vm": "stopped", "cluster": "unavailable", "detail": str(exc)[-300:], "activeLab": get_active_lab()}


def _vm_start_sync() -> dict[str, Any]:
    # Reuse activation so a stopped VM resumes and a deleted VM is deployed
    # from scratch and seeded for the selected lab.
    return activate_lab(get_active_lab())


@app.post("/api/vm/start")
def vm_start() -> Any:
    if get_backend().name == "openshift":
        return _stream_json(lambda: _vm_start_sync())
    return _vm_start_sync()


# --------------------------------------------------------------------------- noVNC relay
def novnc_upstream_url() -> str:
    override = os.environ.get("K8S_LAB_NOVNC_UPSTREAM", "").strip()
    if override:
        return override
    ns = os.environ.get("K8S_LAB_NAMESPACE") or "k8s-learning-labs"
    return f"ws://{backends.VM_NAME}-novnc.{ns}.svc.cluster.local:6080/websockify"


@app.websocket("/ws/novnc")
async def ws_novnc(ws: WebSocket) -> None:
    """Relay noVNC's RFB WebSocket through the web pod.

    The OpenShift router closes an *idle* WebSocket after ~30 s.  noVNC sends
    nothing while the desktop is static, which caused the iframe to reconnect
    every 30-60 s.  Uvicorn pings connected WebSocket clients every 20 s (the
    same mechanism that keeps /ws/terminal alive), so terminating the browser
    leg here and relaying to the noVNC Service keeps the route tunnel busy.
    """
    if get_backend().name != "openshift":
        await ws.close(code=1008)
        return

    # noVNC does not request a WebSocket subprotocol; the browser rejects a
    # response that echoes one the client never offered.
    requested = [
        item.strip()
        for item in (ws.headers.get("sec-websocket-protocol") or "").split(",")
        if item.strip()
    ]
    await ws.accept(subprotocol=requested[0] if requested else None)
    try:
        import websockets

        async with websockets.connect(
            novnc_upstream_url(),
            subprotocols=requested or None,
            ping_interval=20,
            ping_timeout=20,
            max_size=None,
        ) as upstream:

            async def client_to_upstream() -> None:
                while True:
                    try:
                        message = await ws.receive()
                    except WebSocketDisconnect:
                        return
                    if message["type"] == "websocket.disconnect":
                        return
                    data = message.get("bytes")
                    if data is not None:
                        await upstream.send(data)
                        continue
                    text = message.get("text")
                    if text is not None:
                        await upstream.send(text)

            async def upstream_to_client() -> None:
                async for data in upstream:
                    if isinstance(data, bytes):
                        await ws.send_bytes(data)
                    else:
                        await ws.send_text(data)

            tasks = {
                asyncio.create_task(client_to_upstream()),
                asyncio.create_task(upstream_to_client()),
            }
            done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            for task in pending:
                try:
                    await task
                except BaseException:
                    pass
            for task in done:
                try:
                    task.result()
                except (WebSocketDisconnect, RuntimeError, OSError):
                    pass
    except Exception as exc:
        import traceback
        traceback.print_exc()
        print(f"novnc relay error: {type(exc).__name__}: {exc}", flush=True)
        try:
            await ws.close(code=1011)
        except Exception:
            pass


# --------------------------------------------------------------------------- terminal
async def _terminal_loop(ws: WebSocket) -> None:
    master_fd, slave_fd = pty.openpty()
    fcntl.ioctl(master_fd, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 110, 0, 0))
    env = os.environ.copy()
    env.update({
        "TERM": "xterm-256color",
        "COLORTERM": "truecolor",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
    })
    cmd = terminal_command()
    proc: subprocess.Popen | None = None
    try:
        proc = subprocess.Popen(
            cmd, stdin=slave_fd, stdout=slave_fd, stderr=slave_fd,
            env=env, close_fds=True, start_new_session=True,
        )
        os.close(slave_fd)
        slave_fd = -1
        os.set_blocking(master_fd, False)
        loop = asyncio.get_running_loop()

        async def pump_pty() -> None:
            while True:
                waiter: asyncio.Future[None] = loop.create_future()

                def wake() -> None:
                    if not waiter.done():
                        waiter.set_result(None)

                loop.add_reader(master_fd, wake)
                try:
                    await waiter
                finally:
                    try:
                        loop.remove_reader(master_fd)
                    except Exception:
                        pass
                try:
                    data = os.read(master_fd, 65536)
                except BlockingIOError:
                    continue
                except OSError:
                    break
                if not data:
                    break
                await ws.send_bytes(data)

        async def pump_input() -> None:
            while True:
                message = await ws.receive()
                if message.get("type") == "websocket.disconnect":
                    return
                raw = message.get("text")
                if raw is None:
                    if message.get("bytes"):
                        os.write(master_fd, message["bytes"])
                    continue
                try:
                    payload = json.loads(raw)
                except json.JSONDecodeError:
                    os.write(master_fd, raw.encode())
                    continue
                kind = payload.get("type")
                if kind == "input":
                    data = payload.get("data", "")
                    if isinstance(data, str) and data:
                        encoded = data.encode()
                        for start in range(0, len(encoded), 4096):
                            os.write(master_fd, encoded[start:start + 4096])
                elif kind == "resize":
                    try:
                        cols = max(2, min(300, int(payload.get("cols", 110))))
                        rows = max(1, min(120, int(payload.get("rows", 32))))
                        fcntl.ioctl(master_fd, termios.TIOCSWINSZ,
                                    struct.pack("HHHH", rows, cols, 0, 0))
                    except Exception:
                        pass
                elif kind == "ping":
                    await ws.send_text(json.dumps({"type": "pong"}))

        reader = asyncio.create_task(pump_pty())
        writer = asyncio.create_task(pump_input())
        done, pending = await asyncio.wait({reader, writer}, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        for task in pending:
            try:
                await task
            except BaseException:
                pass
        for task in done:
            try:
                task.result()
            except (WebSocketDisconnect, RuntimeError, OSError):
                pass
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        try:
            await ws.send_text(json.dumps({"type": "error", "message": str(exc)}))
        except Exception:
            pass
    finally:
        if slave_fd >= 0:
            try:
                os.close(slave_fd)
            except OSError:
                pass
        try:
            os.close(master_fd)
        except OSError:
            pass
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=2)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass


@app.websocket("/ws/terminal")
async def ws_terminal(ws: WebSocket) -> None:
    await ws.accept()
    await _terminal_loop(ws)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.server:app", host="127.0.0.1", port=int(os.environ.get("K8S_LAB_PORT", "8877")), reload=False)
