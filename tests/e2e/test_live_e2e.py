"""Opt-in end-to-end tests against the real lab VM and browser.

Run with:
    RUN_E2E=1 .venv/bin/pytest -q tests/e2e

These tests require a running server and VM. They intentionally exercise the
real VM (including Stop → Start) and leave timer/score state changed; run
``./lab.sh reset`` afterwards for a clean scorecard.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
URL = os.environ.get("K8S_LAB_URL", "http://127.0.0.1:8877")
RUN_E2E = os.environ.get("RUN_E2E") == "1"

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(not RUN_E2E, reason="live E2E: set RUN_E2E=1 (needs running server + VM)"),
]


def run_script(script: str, timeout: int = 600) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        [sys.executable, str(ROOT / "tests" / script)],
        cwd=str(ROOT), text=True, capture_output=True, timeout=timeout,
    )
    if proc.returncode != 0:
        pytest.fail(
            f"{script} exited {proc.returncode}\n--- stdout ---\n{proc.stdout[-4000:]}\n"
            f"--- stderr ---\n{proc.stderr[-4000:]}"
        )
    return proc


def get_json(path: str) -> dict:
    with urllib.request.urlopen(URL + path, timeout=15) as response:
        return json.load(response)


@pytest.fixture(scope="module", autouse=True)
def ensure_live_vm():
    """Bring a stopped lab VM up so E2E starts from a running environment."""
    try:
        labs = get_json("/api/labs")
    except Exception as exc:
        pytest.fail(f"E2E needs the live server at {URL}: {exc}")
    if not labs.get("vmRunning"):
        proc = subprocess.run(
            [str(ROOT / "lab.sh"), "up"], cwd=str(ROOT), text=True,
            capture_output=True, timeout=600,
        )
        assert proc.returncode == 0, proc.stdout[-2000:] + "\n" + proc.stderr[-2000:]
    deadline = time.time() + 600
    while time.time() < deadline:
        # Re-reading /api/labs also self-heals a timer frozen by the Stop button.
        labs = get_json("/api/labs")
        health = get_json("/api/health")
        if labs.get("vmRunning") and health.get("cluster") == "ready" and health.get("readyNodes") == 3:
            return
        time.sleep(3)
    pytest.fail("live lab did not become running and Ready for the E2E tests")


def test_live_labs_and_health_api():
    labs = get_json("/api/labs")
    assert labs["active"] in {"ckad", "ckadb", "cka", "ckab", "cks", "cksb"}
    assert labs["vmState"] == "running"
    assert labs["vmRunning"] is True
    assert len(labs["labs"]) == 6
    assert {lab["id"] for lab in labs["labs"]} == {"ckad", "ckadb", "cka", "ckab", "cks", "cksb"}
    health = get_json("/api/health")
    assert health["cluster"] == "ready"
    assert health["readyNodes"] == health["totalNodes"] == 3
    assert health["version"] == "v1.37.4"


def test_iac_manifest_validation():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "tools/lab_iac.py"), "validate", "all"],
        cwd=str(ROOT), text=True, capture_output=True, timeout=30,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert proc.stdout.count(": OK") == 6


def test_launcher_browser_smoke():
    run_script("home_smoke.py", timeout=300)


def test_simulator_browser_smoke():
    run_script("ui_smoke.py", timeout=300)


def test_stop_resume_browser_smoke():
    """This stops and restarts the shared VM; it is the slow E2E test."""
    run_script("stop_resume_smoke.py", timeout=900)


def test_real_xfce_desktop_notes_and_novnc():
    """The simulator's primary desktop is a real XFCE session inside the VM."""
    import subprocess as _subprocess
    import time as _time
    import urllib.request as _url

    # Host-side noVNC forward and the full-window desktop route.
    deadline = _time.time() + 60
    while _time.time() < deadline:
        try:
            with _url.urlopen("http://127.0.0.1:16082/vnc.html", timeout=3) as response:
                if response.status == 200:
                    break
        except Exception:
            pass
        _time.sleep(1)
    else:
        pytest.fail("noVNC did not answer on 127.0.0.1:16082")
    with _url.urlopen(URL + "/desktop", timeout=10) as response:
        assert "xfce-live-frame" in response.read().decode()
    labs = get_json("/api/labs")
    assert labs["active"] in {"ckad", "ckadb", "cka", "ckab", "cks", "cksb"}
    # The embedded frame URL comes from the simulator page.
    with _url.urlopen(URL + f"/lab/{labs['active']}", timeout=10) as response:
        assert "xfceFrame" in response.read().decode()

    script = (
        "export KUBECONFIG=/home/candidate/.kube/config; "
        "systemctl is-active --quiet tigervncserver@:1.service && "
        "systemctl is-active --quiet k8s-learning-labs-novnc.service && "
        "pgrep -x xfce4-session >/dev/null && pgrep -x xfwm4 >/dev/null && "
        "pgrep -x xfdesktop >/dev/null && pgrep -x xfce4-panel >/dev/null && "
        "test -f /home/candidate/Desktop/notes.desktop && "
        "test -f /home/candidate/Desktop/terminal.desktop && "
        "test -f /home/candidate/Desktop/guide.desktop && "
        "test -f /home/candidate/Lab-Notes.md && "
        "grep -q 'Lab Notes' /home/candidate/Desktop/notes.desktop && echo XFCE_OK"
    )
    proc = _subprocess.run(
        [str(ROOT / ".tools/bin/limactl"), "shell", "k8s-learning-lab", "--", "bash", "-lc", script],
        cwd=str(ROOT), text=True, capture_output=True, timeout=60,
    )
    assert proc.returncode == 0 and "XFCE_OK" in proc.stdout, proc.stdout + proc.stderr
