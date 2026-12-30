#!/usr/bin/env python3
"""Validators for the 17 original CKAD exercises in K8s Learning Labs.

Run inside the lab VM by the web app:  python3 /lab/app/validators.py 4
Prints one JSON object: {"passed": bool, "checks": [...], "summary": str,
"pointsEarned": float, "maxPoints": float}.
"""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover - the VM installs python3-yaml
    yaml = None

KUBECTL = "/usr/bin/kubectl"
KUBECONFIG = "/home/candidate/.kube/config"


# --------------------------------------------------------------------------- checks
class Checks:
    """Accumulate weighted checks. Passing requires every check; partial credit is proportional."""

    def __init__(self) -> None:
        self.items: list[dict] = []

    def add(self, ok: bool, name: str, detail: str = "", weight: float = 1.0) -> None:
        self.items.append({
            "ok": bool(ok), "name": name, "detail": detail.strip(), "weight": float(weight)
        })

    def result(self, max_points: float = 1.0) -> dict:
        passed = bool(self.items) and all(item["ok"] for item in self.items)
        ok_count = sum(1 for item in self.items if item["ok"])
        total_weight = sum(item.get("weight", 1.0) for item in self.items) or 1.0
        earned_weight = sum(item.get("weight", 1.0) for item in self.items if item["ok"])
        earned = max_points if passed else round(max_points * earned_weight / total_weight, 2)
        return {
            "passed": passed,
            "checks": self.items,
            "summary": f"{ok_count}/{len(self.items)} checks passed · {earned:g}/{max_points:g} points",
            "pointsEarned": earned,
            "maxPoints": max_points,
        }


# --------------------------------------------------------------------------- helpers
def kube(*args: str, timeout: int = 30, stdin: str | None = None) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["KUBECONFIG"] = KUBECONFIG
    env.setdefault("LANG", "C.UTF-8")
    return subprocess.run([KUBECTL, *args], input=stdin, text=True,
                          capture_output=True, timeout=timeout, env=env)


def kjson(resource: str, name: str | None = None, ns: str | None = None,
          selector: str | None = None) -> tuple[dict | None, str]:
    args = ["get", resource]
    if name:
        args.append(name)
    if ns:
        args += ["-n", ns]
    if selector:
        args += ["-l", selector]
    args += ["-o", "json"]
    p = kube(*args, timeout=35)
    if p.returncode != 0:
        text = (p.stderr or p.stdout).strip()
        return None, text.splitlines()[-1] if text else "kubectl failed"
    try:
        return json.loads(p.stdout), ""
    except json.JSONDecodeError as exc:
        return None, f"Invalid kubectl JSON: {exc}"


def kjson_list(resource: str, ns: str | None = None, selector: str | None = None) -> tuple[list, str]:
    obj, err = kjson(resource, ns=ns, selector=selector)
    if err or obj is None:
        return [], err
    return obj.get("items", []), ""


def file_text(path: str) -> tuple[str | None, str]:
    p = Path(path)
    if not p.exists():
        return None, f"{path} does not exist"
    try:
        return p.read_text(errors="replace"), ""
    except OSError as exc:
        return None, str(exc)


def load_yaml_all(text: str) -> list:
    if yaml is None:
        raise RuntimeError("PyYAML is not installed in the VM")
    return [item for item in yaml.safe_load_all(text) if item is not None]


def parse_quantity(value: str | int | float) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    m = re.fullmatch(r"([+-]?(?:\d+\.?\d*|\.\d+))(?:[eE]([+-]?\d+))?([EPTGMK]i?|m)?", s)
    if not m:
        raise ValueError(f"not a quantity: {value!r}")
    number = float(m.group(1)) * (10 ** int(m.group(2) or 0))
    suffix = m.group(3) or ""
    factors = {"Ki": 1024, "Mi": 1024 ** 2, "Gi": 1024 ** 3, "Ti": 1024 ** 4,
               "K": 1e3, "M": 1e6, "G": 1e9, "T": 1e12, "m": 1e-3}
    return number * factors.get(suffix, 1.0)


def same_quantity(a: object, b: str) -> bool:
    try:
        return abs(parse_quantity(a) - parse_quantity(b)) < 1e-9
    except Exception:
        return False


def pod_spec(obj: dict) -> dict:
    return obj.get("spec", {}).get("template", {}).get("spec", {})


def container_named(spec: dict, name: str, init: bool = False) -> dict | None:
    for container in spec.get("initContainers" if init else "containers", []):
        if container.get("name") == name:
            return container
    return None


def first_container(spec: dict, init: bool = False) -> dict | None:
    arr = spec.get("initContainers" if init else "containers", [])
    return arr[0] if arr else None


def command_string(container: dict) -> str:
    pieces: list[str] = []
    for key in ("command", "args"):
        value = container.get(key)
        if isinstance(value, list):
            pieces += [str(v) for v in value]
        elif isinstance(value, str):
            pieces.append(value)
    return " ".join(pieces)


def http_get(url: str, timeout: float = 6.0, headers: dict | None = None) -> tuple[int | None, str]:
    request = urllib.request.Request(url, headers=headers or {})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=timeout) as response:
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")
    except Exception as exc:
        return None, str(exc)


def selector_matches(selector: dict | None, labels: dict | None) -> bool:
    return all((labels or {}).get(k) == v for k, v in (selector or {}).items())


def rollout_ready(dep: dict, replicas: int | None = None) -> tuple[bool, str]:
    wanted = replicas if replicas is not None else dep.get("spec", {}).get("replicas", 1)
    st = dep.get("status", {})
    got = st.get("readyReplicas", 0)
    available = st.get("availableReplicas", 0)
    observed = st.get("observedGeneration", 0)
    generation = dep.get("metadata", {}).get("generation", 0)
    return (got >= wanted and available >= wanted and observed >= generation,
            f"ready={got}/{wanted}, available={available}, observedGeneration={observed}/{generation}")


def pod_ready(pod: dict) -> bool:
    return any(c.get("type") == "Ready" and c.get("status") == "True"
               for c in pod.get("status", {}).get("conditions", []) or [])


def deployment_pods(dep: dict, ns: str) -> list[dict]:
    sel = dep.get("spec", {}).get("selector", {}).get("matchLabels", {})
    if not sel:
        return []
    pods, _ = kjson_list("pods", ns=ns, selector=",".join(f"{k}={v}" for k, v in sel.items()))
    return pods


def exec_out(ns: str, pod: str, *args: str, container: str | None = None,
             timeout: int = 20) -> subprocess.CompletedProcess:
    cmd = ["-n", ns, "exec", pod]
    if container:
        cmd += ["-c", container]
    cmd += ["--", *args]
    return kube(*cmd, timeout=timeout)


def docker(*args: str, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(["sudo", "-n", "docker", *args], text=True,
                          capture_output=True, timeout=timeout)


def docker_inspect(ref: str) -> tuple[dict | None, str]:
    p = docker("inspect", ref)
    if p.returncode != 0:
        text = (p.stderr or p.stdout).strip()
        return None, text.splitlines()[-1] if text else "docker inspect failed"
    try:
        data = json.loads(p.stdout)
        return (data[0] if data else None), ""
    except Exception as exc:
        return None, str(exc)


def can_i(verb: str, resource: str, namespace: str | None = None,
          user: str | None = None, group: str | None = None) -> bool:
    args = ["auth", "can-i", verb, resource]
    if namespace:
        args += ["-n", namespace]
    if user:
        args += [f"--as={user}"]
    if group:
        args += [f"--as-group={group}"]
    p = kube(*args)
    return p.returncode == 0 and (p.stdout or "").strip().lower().startswith("yes")


def _intish(value: object) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _effective_security(container: dict, spec: dict, key: str):
    """Return a securityContext field from the container or Pod level (container wins)."""
    cctx = container.get("securityContext") or {}
    if key in cctx:
        return cctx.get(key)
    return (spec.get("securityContext") or {}).get(key)


def _exec_http_ok(ns: str, deploy: str, url: str, expect: str = "nginx") -> tuple[bool, str]:
    p = kube("-n", ns, "exec", f"deployment/{deploy}", "--", "wget", "-q", "-T", "2", "-O", "-", url,
             timeout=15)
    out = (p.stdout + "\n" + p.stderr).strip()
    return p.returncode == 0 and expect in out.lower(), out[-160:]


def _probe_until(check, attempts: int = 8, delay: float = 1.0) -> tuple[bool, str]:
    last = ""
    for i in range(attempts):
        ok, last = check()
        if ok:
            return True, last
        if i + 1 < attempts:
            time.sleep(delay)
    return False, last


# --------------------------------------------------------------------------- CKAD validators
def v1(c: Checks) -> None:
    ref = "registry.labs.local:5000/ckad/greeter:v1"
    image, err = docker_inspect(ref)
    c.add(image is not None, "Greeting image exists locally", err or ref, weight=2)
    cfg = (image or {}).get("Config", {}) or {}
    user = str(cfg.get("User", ""))
    c.add(user.split(":")[0] == "10001", "Image runs as UID 10001", f"User={user!r}", weight=2)
    c.add("8080/tcp" in (cfg.get("ExposedPorts") or {}), "Image exposes port 8080",
          f"ExposedPorts={(cfg.get('ExposedPorts') or {}).keys()}", weight=1)
    cmd = " ".join(cfg.get("Cmd") or [])
    c.add("httpd" in cmd.lower() and "8080" in cmd, "Image CMD runs BusyBox httpd on 8080",
          f"Cmd={cfg.get('Cmd')!r}", weight=1)
    if image is not None:
        p = docker("run", "--rm", "--entrypoint", "cat", ref, "/var/www/index.html", timeout=25)
        c.add(p.returncode == 0 and "Meridian Greetings" in p.stdout,
              "Image serves index.html from /var/www", (p.stdout or p.stderr).strip()[-140:], weight=2)
    else:
        c.add(False, "Image serves index.html from /var/www", "image missing", weight=2)
    dep, derr = kjson("deployment", "greeter", "ckad-build")
    c.add(dep is not None, "Deployment greeter exists in ckad-build", derr or "found", weight=1)
    if dep:
        spec = pod_spec(dep)
        web = container_named(spec, "web")
        c.add(bool(web) and web.get("image") == ref, "Container web uses the pushed greeting image",
              f"image={(web or {}).get('image')!r}", weight=2)
        c.add(dep.get("spec", {}).get("replicas") == 2, "Deployment has two replicas",
              f"replicas={dep.get('spec', {}).get('replicas')}", weight=1)
        ok, detail = rollout_ready(dep, 2)
        c.add(ok, "Greeter Deployment is Ready", detail, weight=2)
    else:
        c.add(False, "Container web uses the pushed greeting image", "deployment missing", weight=2)


def v2(c: Checks) -> None:
    cj, err = kjson("cronjob", "inventory-sync", "ckad-jobs")
    c.add(cj is not None, "CronJob inventory-sync exists in ckad-jobs", err or "found", weight=1)
    if cj:
        spec = cj.get("spec", {}) or {}
        c.add(spec.get("schedule") == "*/15 * * * *", "Schedule is every 15 minutes",
              f"schedule={spec.get('schedule')!r}", weight=2)
        c.add(spec.get("concurrencyPolicy") == "Forbid", "Concurrent runs are forbidden",
              f"concurrencyPolicy={spec.get('concurrencyPolicy')!r}", weight=1)
        c.add(_intish(spec.get("successfulJobsHistoryLimit")) == 2, "Successful history limit is 2",
              f"limit={spec.get('successfulJobsHistoryLimit')!r}", weight=1)
        c.add(_intish(spec.get("failedJobsHistoryLimit")) == 1, "Failed history limit is 1",
              f"limit={spec.get('failedJobsHistoryLimit')!r}", weight=1)
        ps = spec.get("jobTemplate", {}).get("spec", {}).get("template", {}).get("spec", {})
        cont = container_named(ps, "counter")
        cmd = command_string(cont or {})
        c.add(bool(cont) and cont.get("image") == "busybox:1.36" and "echo inventory-check" in cmd,
              "Container counter uses the required image and command",
              f"image={(cont or {}).get('image')!r}, command={cmd[:130]!r}", weight=2)
    else:
        c.add(False, "Schedule is every 15 minutes", "cronjob missing", weight=2)


def v3(c: Checks) -> None:
    dep, err = kjson("deployment", "checkout", "ckad-patterns")
    c.add(dep is not None, "Deployment checkout exists", err or "found", weight=1)
    if not dep:
        return
    spec = pod_spec(dep)
    containers = spec.get("containers", []) or []
    api = container_named(spec, "api")
    tail = container_named(spec, "log-tail")
    c.add(bool(api), "Original api container remains", "" if api else "api container missing", weight=1)
    c.add(bool(tail), "Sidecar log-tail container exists", "" if tail else "log-tail missing", weight=2)
    if tail:
        c.add(tail.get("image") == "busybox:1.36", "Sidecar uses busybox:1.36",
              f"image={tail.get('image')!r}", weight=1)
        cmd = command_string(tail)
        c.add("tail" in cmd.lower() and "access.log" in cmd,
              "Sidecar follows checkout access.log", f"command={cmd[:180]!r}", weight=2)
    volumes = {v.get("name"): v for v in (spec.get("volumes") or [])}
    c.add("checkout-logs" in volumes and "emptyDir" in volumes.get("checkout-logs", {}),
          "Shared volume checkout-logs is an emptyDir", f"volumes={sorted(volumes)}", weight=2)
    def mounted(cont: dict | None) -> bool:
        return bool(cont) and any(m.get("name") == "checkout-logs" and
                                  m.get("mountPath") == "/var/log/checkout"
                                  for m in (cont.get("volumeMounts") or []))
    c.add(mounted(api) and mounted(tail), "Both containers mount checkout-logs at /var/log/checkout",
          f"api={mounted(api)}, log-tail={mounted(tail)}", weight=2)
    ok, detail = rollout_ready(dep)
    c.add(ok, "Checkout Deployment is Ready", detail, weight=1)


def v4(c: Checks) -> None:
    pod, err = kjson("pod", "report-builder", "ckad-patterns")
    c.add(pod is not None, "Pod report-builder exists", err or "found", weight=1)
    if not pod:
        return
    spec = pod.get("spec", {}) or {}
    init = container_named(spec, "seed", init=True)
    main = container_named(spec, "report")
    c.add(bool(init), "Init container seed exists", "" if init else "missing", weight=1)
    c.add(bool(main), "Main container report exists", "" if main else "missing", weight=1)
    if init:
        cmd = command_string(init)
        c.add(init.get("image") == "busybox:1.36" and "report.txt" in cmd and "ready-to-build" in cmd,
              "seed writes the expected marker to /work/report.txt", f"cmd={cmd[:180]!r}", weight=2)
    if main:
        c.add(main.get("image") == "busybox:1.36" and "report.txt" in command_string(main),
              "report container reads the shared file", f"cmd={command_string(main)[:180]!r}", weight=1)
    volumes = {v.get("name"): v for v in (spec.get("volumes") or [])}
    c.add("work" in volumes and "emptyDir" in volumes.get("work", {}),
          "EmptyDir volume work exists", f"volumes={sorted(volumes)}", weight=1)
    mk = lambda cont: bool(cont) and any(m.get("name") == "work" and m.get("mountPath") == "/work"
                                          for m in (cont.get("volumeMounts") or []))
    c.add(mk(init) and mk(main), "Both containers mount work at /work", "", weight=1)
    ready = pod.get("status", {}).get("phase") == "Running" and pod_ready(pod)
    c.add(ready, "report-builder Pod is Running and Ready",
          f"phase={pod.get('status', {}).get('phase')!r}, ready={pod_ready(pod)}", weight=2)
    if ready:
        p = exec_out("ckad-patterns", "report-builder", "cat", "/work/report.txt")
        c.add(p.returncode == 0 and p.stdout.strip() == "ready-to-build",
              "The shared file contains exactly ready-to-build", (p.stdout or p.stderr).strip()[:120], weight=3)


def v5(c: Checks) -> None:
    pvc, err = kjson("persistentvolumeclaim", "media-claim", "ckad-storage")
    c.add(pvc is not None, "PVC media-claim exists", err or "found", weight=1)
    if pvc:
        c.add(pvc.get("status", {}).get("phase") == "Bound", "PVC is Bound",
              f"phase={pvc.get('status', {}).get('phase')!r}", weight=2)
        c.add("ReadWriteOnce" in (pvc.get("spec", {}).get("accessModes") or []),
              "PVC requests ReadWriteOnce", "", weight=1)
        c.add(pvc.get("spec", {}).get("storageClassName") in (None, ""),
              "PVC has no StorageClass", f"storageClassName={pvc.get('spec', {}).get('storageClassName')!r}", weight=1)
        c.add(same_quantity((pvc.get("spec", {}).get("resources", {}).get("requests", {}) or {}).get("storage"), "500Mi"),
              "PVC requests 500Mi", "", weight=1)
    pod, perr = kjson("pod", "album-reader", "ckad-storage")
    c.add(pod is not None, "Pod album-reader exists", perr or "found", weight=1)
    if pod:
        spec = pod.get("spec", {}) or {}
        vols = {v.get("name"): v for v in (spec.get("volumes") or [])}
        claims = [v.get("persistentVolumeClaim", {}).get("claimName") for v in vols.values()
                  if "persistentVolumeClaim" in v]
        c.add("media-claim" in claims, "Pod references media-claim", f"claims={claims}", weight=1)
        cont = first_container(spec)
        c.add(bool(cont) and any(m.get("mountPath") == "/mnt/media" for m in (cont.get("volumeMounts") or [])),
              "Pod mounts the claim at /mnt/media", "", weight=1)
        c.add(pod.get("status", {}).get("phase") == "Running" and pod_ready(pod),
              "Album reader is Running and Ready", f"phase={pod.get('status', {}).get('phase')!r}", weight=1)


def v6(c: Checks) -> None:
    dep, err = kjson("deployment", "catalog", "ckad-deploy")
    c.add(dep is not None, "Deployment catalog exists", err or "found", weight=1)
    if not dep:
        return
    web = container_named(pod_spec(dep), "web")
    c.add(bool(web) and web.get("image") == "nginx:1.27", "catalog runs nginx:1.27",
          f"image={(web or {}).get('image')!r}", weight=2)
    strategy = dep.get("spec", {}).get("strategy", {}) or {}
    c.add(strategy.get("type") == "RollingUpdate", "Deployment uses RollingUpdate",
          f"type={strategy.get('type')!r}", weight=1)
    ru = strategy.get("rollingUpdate", {}) or {}
    c.add(str(ru.get("maxSurge")) == "1", "maxSurge is 1", f"maxSurge={ru.get('maxSurge')!r}", weight=1)
    c.add(str(ru.get("maxUnavailable")) in {"0", "0%"}, "maxUnavailable is 0",
          f"maxUnavailable={ru.get('maxUnavailable')!r}", weight=1)
    c.add(dep.get("spec", {}).get("replicas") == 3, "Deployment keeps three replicas",
          f"replicas={dep.get('spec', {}).get('replicas')}", weight=1)
    ok, detail = rollout_ready(dep, 3)
    c.add(ok, "Catalog rollout is Ready", detail, weight=2)


def v7(c: Checks) -> None:
    green, err = kjson("deployment", "checkout-green", "ckad-deploy")
    c.add(green is not None, "Deployment checkout-green exists", err or "found", weight=1)
    blue, berr = kjson("deployment", "checkout-blue", "ckad-deploy")
    c.add(blue is not None, "Blue Deployment was left in place", berr or "found", weight=1)
    green_labels = (green or {}).get("spec", {}).get("template", {}).get("metadata", {}).get("labels", {}) or {}
    blue_labels = (blue or {}).get("spec", {}).get("template", {}).get("metadata", {}).get("labels", {}) or \
                  {"app": "checkout", "track": "blue"}
    if green:
        c.add(green.get("spec", {}).get("replicas") == 2, "Green has two replicas", "", weight=1)
        web = container_named(pod_spec(green), "web") or first_container(pod_spec(green))
        c.add(bool(web) and web.get("image") == "nginx:1.27", "Green runs nginx:1.27",
              f"image={(web or {}).get('image')!r}", weight=1)
        c.add(green_labels.get("app") == "checkout" and green_labels.get("track") == "green",
              "Green Pod template has app=checkout and track=green",
              f"labels={green_labels}", weight=1)
        ok, detail = rollout_ready(green, 2)
        c.add(ok, "Green rollout is Ready", detail, weight=1)
    service, serr = kjson("service", "checkout-svc", "ckad-deploy")
    c.add(service is not None, "Service checkout-svc exists", serr or "found", weight=1)
    if service:
        sel = service.get("spec", {}).get("selector", {}) or {}
        selects_green = selector_matches(sel, green_labels)
        selects_blue = selector_matches(sel, blue_labels)
        c.add(selects_green and not selects_blue, "Service selects only the green Pods",
              f"selector={sel}, green={selects_green}, blue={selects_blue}", weight=2)
        ports = service.get("spec", {}).get("ports", []) or []
        c.add(any(int(p.get("port", 0)) == 80 and str(p.get("targetPort", 80)) in {"80", "http"} for p in ports),
              "Service keeps port 80 and targets the nginx port", f"ports={ports}", weight=1)


def v8(c: Checks) -> None:
    p = subprocess.run(["helm", "list", "-n", "ckad-helm", "-o", "json"], text=True, capture_output=True, timeout=30)
    releases = []
    if p.returncode == 0:
        try:
            releases = json.loads(p.stdout or "[]")
        except json.JSONDecodeError:
            releases = []
    release = next((r for r in releases if r.get("name") == "ledger"), None)
    c.add(release is not None, "Helm release ledger exists in ckad-helm", (p.stderr or "").strip()[:120] or "found", weight=2)
    c.add(release is not None and release.get("status") == "deployed", "Helm release is deployed",
          f"status={(release or {}).get('status')!r}", weight=1)
    vp = subprocess.run(["helm", "get", "values", "ledger", "-n", "ckad-helm", "-o", "json"],
                       text=True, capture_output=True, timeout=30)
    try:
        vals = json.loads(vp.stdout or "{}") or {}
    except json.JSONDecodeError:
        vals = {}
    c.add(str(vals.get("replicaCount")) == "2", "Helm value replicaCount is 2",
          f"replicaCount={vals.get('replicaCount')!r}", weight=1)
    c.add(str((vals.get("image") or {}).get("tag", "")) == "1.27-alpine",
          "Helm image tag override is 1.27-alpine", f"values={vals!r}", weight=2)
    dep, derr = kjson("deployment", "ledger", "ckad-helm")
    c.add(dep is not None, "Chart Deployment ledger exists", derr or "found", weight=1)
    if dep:
        web = container_named(pod_spec(dep), "web") or first_container(pod_spec(dep))
        c.add(bool(web) and str(web.get("image", "")).endswith(":1.27-alpine"),
              "Deployment uses nginx:1.27-alpine", f"image={(web or {}).get('image')!r}", weight=1)
        c.add(dep.get("spec", {}).get("replicas") == 2, "Deployment has two replicas",
              f"replicas={dep.get('spec', {}).get('replicas')}", weight=1)
        ok, detail = rollout_ready(dep, 2)
        c.add(ok, "Ledger Deployment is Ready", detail, weight=2)


def v9(c: Checks) -> None:
    dep, err = kjson("deployment", "pulse-api", "ckad-kustomize")
    c.add(dep is not None, "Kustomize Deployment pulse-api exists", err or "found", weight=1)
    if not dep:
        return
    c.add(dep.get("spec", {}).get("replicas") == 2, "Deployment has two replicas",
          f"replicas={dep.get('spec', {}).get('replicas')}", weight=1)
    web = container_named(pod_spec(dep), "api") or first_container(pod_spec(dep))
    c.add(bool(web) and web.get("image") == "nginx:1.27", "Image is nginx:1.27",
          f"image={(web or {}).get('image')!r}", weight=2)
    labels = dep.get("metadata", {}).get("labels", {}) or {}
    c.add(labels.get("env") == "prod", "Deployment has label env=prod", f"labels={labels}", weight=1)
    c.add(dep.get("apiVersion") == "apps/v1", "Deployment API version is apps/v1",
          f"apiVersion={dep.get('apiVersion')!r}", weight=1)
    ok, detail = rollout_ready(dep, 2)
    c.add(ok, "Pulse API Deployment is Ready", detail, weight=2)


def v10(c: Checks) -> None:
    dep, err = kjson("deployment", "edge-gateway", "ckad-observe")
    c.add(dep is not None, "Deployment edge-gateway exists", err or "found", weight=1)
    if not dep:
        return
    edge = container_named(pod_spec(dep), "edge")
    c.add(bool(edge), "Container edge exists", "" if edge else "missing", weight=1)
    def probe(name: str, path: str) -> bool:
        http = (edge or {}).get(name, {}).get("httpGet", {}) or {}
        return http.get("path") == path and str(http.get("port")) == "80"
    c.add(probe("startupProbe", "/healthz"), "startupProbe GET /healthz on port 80",
          f"startupProbe={(edge or {}).get('startupProbe')!r}", weight=1)
    c.add(probe("readinessProbe", "/ready"), "readinessProbe GET /ready on port 80",
          f"readinessProbe={(edge or {}).get('readinessProbe')!r}", weight=1)
    c.add(probe("livenessProbe", "/live"), "livenessProbe GET /live on port 80",
          f"livenessProbe={(edge or {}).get('livenessProbe')!r}", weight=1)
    ok, detail = rollout_ready(dep)
    c.add(ok, "edge-gateway is Ready with all probes passing", detail, weight=2)


def v11(c: Checks) -> None:
    text, err = file_text("/course/ckad/11/code.txt")
    c.add(text is not None, "Answer file /course/ckad/11/code.txt exists", err or "found", weight=1)
    c.add(text is not None and text.strip() == "BIRCH-47", "The retry code is BIRCH-47",
          ("value=" + (text or "").strip()[:80]) if text is not None else "no file", weight=2)


def v12(c: Checks) -> None:
    secret, serr = kjson("secret", "storefront-secret", "ckad-config")
    c.add(secret is not None, "Secret storefront-secret exists", serr or "found", weight=1)
    value = ""
    if secret:
        raw = (secret.get("data") or {}).get("DISCOUNT_CODE", "")
        try:
            value = base64.b64decode(raw).decode()
        except Exception:
            value = ""
        c.add(value.strip() == "WELCOME25", "DISCOUNT_CODE is the trimmed file value",
              f"decoded length={len(value)}", weight=2)
    dep, derr = kjson("deployment", "storefront-api", "ckad-config")
    c.add(dep is not None, "Deployment storefront-api exists", derr or "found", weight=1)
    if not dep:
        return
    spec = pod_spec(dep)
    api = container_named(spec, "api") or first_container(spec)
    env = (api or {}).get("env", []) or []
    envmap = {e.get("name"): e for e in env}
    c_ok = False
    d_ok = False
    for e in env:
        vf = e.get("valueFrom") or {}
        if e.get("name") == "CURRENCY":
            cm = vf.get("configMapKeyRef") or {}
            if cm.get("name") == "storefront-settings" and cm.get("key") == "CURRENCY":
                c_ok = True
        if e.get("name") == "DISCOUNT_CODE":
            sk = vf.get("secretKeyRef") or {}
            if sk.get("name") == "storefront-secret" and sk.get("key") == "DISCOUNT_CODE":
                d_ok = True
    for ef in (api or {}).get("envFrom", []) or []:
        if (ef.get("configMapRef") or {}).get("name") == "storefront-settings":
            c_ok = True
        if (ef.get("secretRef") or {}).get("name") == "storefront-secret":
            d_ok = True
    c.add(c_ok, "CURRENCY comes from the storefront-settings ConfigMap", "", weight=1)
    c.add(d_ok, "DISCOUNT_CODE comes from the storefront-secret Secret", "", weight=1)
    volumes = {v.get("name"): v for v in (spec.get("volumes") or [])}
    vname = next((n for n, v in volumes.items()
                  if (v.get("configMap") or {}).get("name") == "storefront-settings"), None)
    mount_ok = False
    read_ok = False
    if vname:
        for m in (api or {}).get("volumeMounts", []) or []:
            if m.get("name") == vname and m.get("mountPath") == "/etc/storefront-settings":
                mount_ok = True
                read_ok = bool(m.get("readOnly"))
    c.add(mount_ok, "ConfigMap volume is mounted at /etc/storefront-settings", f"volume={vname!r}", weight=2)
    c.add(read_ok, "ConfigMap mount is read-only", "", weight=1)
    ok, detail = rollout_ready(dep)
    c.add(ok, "Storefront Deployment is Ready", detail, weight=1)


def v13(c: Checks) -> None:
    sa, err = kjson("serviceaccount", "billing-sa", "ckad-security")
    c.add(sa is not None, "ServiceAccount billing-sa exists", err or "found", weight=1)
    dep, derr = kjson("deployment", "billing-api", "ckad-security")
    c.add(dep is not None, "Deployment billing-api exists", derr or "found", weight=1)
    if not dep:
        return
    spec = pod_spec(dep)
    c.add(spec.get("serviceAccountName") == "billing-sa", "Pod uses billing-sa",
          f"serviceAccountName={spec.get('serviceAccountName')!r}", weight=1)
    automount = spec.get("automountServiceAccountToken")
    if automount is None and sa is not None:
        automount = sa.get("automountServiceAccountToken")
    c.add(automount is False, "Automatic service-account token mounting is disabled",
          f"automountServiceAccountToken={automount!r}", weight=2)
    api = container_named(spec, "api") or first_container(spec)
    c.add(_effective_security(api or {}, spec, "runAsNonRoot") is True, "runAsNonRoot is true", "", weight=1)
    c.add(_intish(_effective_security(api or {}, spec, "runAsUser")) == 20001, "runAsUser is 20001",
          f"runAsUser={_effective_security(api or {}, spec, 'runAsUser')!r}", weight=1)
    sctx = (api or {}).get("securityContext") or {}
    c.add(sctx.get("readOnlyRootFilesystem") is True, "readOnlyRootFilesystem is true", "", weight=1)
    c.add(sctx.get("allowPrivilegeEscalation") is False, "allowPrivilegeEscalation is false", "", weight=1)
    drops = (sctx.get("capabilities") or {}).get("drop") or []
    c.add("ALL" in [str(x).upper() for x in drops], "All capabilities are dropped", f"drop={drops}", weight=1)
    c.add((sctx.get("seccompProfile") or {}).get("type") == "RuntimeDefault" or
          (spec.get("securityContext", {}).get("seccompProfile") or {}).get("type") == "RuntimeDefault",
          "seccomp profile is RuntimeDefault", "", weight=1)
    ok, detail = rollout_ready(dep)
    c.add(ok, "Billing Deployment is Ready", detail, weight=1)


def v14(c: Checks) -> None:
    rq, err = kjson("resourcequota", "team-budget", "ckad-scale")
    c.add(rq is not None, "ResourceQuota team-budget exists", err or "found", weight=1)
    if rq:
        hard = rq.get("spec", {}).get("hard", {}) or {}
        c.add(_intish(hard.get("pods")) == 6, "Quota hard pods=6", f"pods={hard.get('pods')!r}", weight=1)
        for key, expected in (("requests.cpu", "1"), ("requests.memory", "512Mi"),
                              ("limits.cpu", "3"), ("limits.memory", "1Gi")):
            c.add(same_quantity(hard.get(key), expected), f"Quota {key}={expected}",
                  f"{key}={hard.get(key)!r}", weight=1)
    dep, derr = kjson("deployment", "report-api", "ckad-scale")
    c.add(dep is not None, "Deployment report-api exists", derr or "found", weight=1)
    if not dep:
        return
    c.add(dep.get("spec", {}).get("replicas") == 2, "Deployment has two replicas",
          f"replicas={dep.get('spec', {}).get('replicas')}", weight=1)
    api = container_named(pod_spec(dep), "api") or first_container(pod_spec(dep))
    c.add(bool(api) and api.get("image") == "busybox:1.36", "Container api uses busybox:1.36",
          f"image={(api or {}).get('image')!r}", weight=1)
    res = (api or {}).get("resources", {}) or {}
    for section, key, expected in (("requests", "cpu", "100m"), ("requests", "memory", "64Mi"),
                                    ("limits", "cpu", "300m"), ("limits", "memory", "128Mi")):
        c.add(same_quantity((res.get(section) or {}).get(key), expected),
              f"{section}.{key}={expected}", weight=1)
    ok, detail = rollout_ready(dep)
    c.add(ok, "Report API Deployment is Ready", detail, weight=2)


def v15(c: Checks) -> None:
    crd, err = kjson("customresourcedefinition", "widgets.learning.labs")
    c.add(crd is not None, "Widget CRD is installed", err or "found", weight=1)
    if crd:
        cond = next((x for x in (crd.get("status", {}).get("conditions") or [])
                     if x.get("type") == "Established"), {})
        c.add(cond.get("status") == "True", "Widget CRD is Established",
              f"status={cond.get('status')!r}", weight=1)
        c.add(crd.get("spec", {}).get("group") == "learning.labs" and
              crd.get("spec", {}).get("names", {}).get("kind") == "Widget",
              "CRD group and kind are learning.labs / Widget", "", weight=1)
    obj, oerr = kjson("widgets.learning.labs", "signup-widget", "ckad-extend")
    c.add(obj is not None, "Widget signup-widget exists", oerr or "found", weight=1)
    if obj:
        spec = obj.get("spec", {}) or {}
        c.add(_intish(spec.get("size")) == 3, "Widget spec.size is 3", f"size={spec.get('size')!r}", weight=2)
        c.add(spec.get("colour") == "gold", "Widget spec.colour is gold", f"colour={spec.get('colour')!r}", weight=1)


def v16(c: Checks) -> None:
    ingress, err = kjson("ingress", "cafe", "ckad-net")
    c.add(ingress is not None, "Ingress cafe exists in ckad-net", err or "found", weight=1)
    if ingress:
        ann = ingress.get("metadata", {}).get("annotations", {}) or {}
        cls = ingress.get("spec", {}).get("ingressClassName") or ann.get("kubernetes.io/ingress.class")
        c.add(cls == "nginx", "Ingress uses the nginx class", f"class={cls!r}", weight=1)
        found = False
        for rule in ingress.get("spec", {}).get("rules", []) or []:
            if rule.get("host") != "cafe.labs.local":
                continue
            for p in (rule.get("http") or {}).get("paths", []) or []:
                backend = p.get("backend", {}) or {}
                service = backend.get("service", {}) or {}
                port = service.get("port", {}) or {}
                if (p.get("path") == "/" and p.get("pathType") == "Prefix" and
                    service.get("name") == "cafe" and (port.get("number") == 80 or port.get("name") == "http")):
                    found = True
        c.add(found, "Host cafe.labs.local routes / to service cafe port 80", "", weight=2)
    dep, derr = kjson("deployment", "cafe", "ckad-net")
    c.add(dep is not None and rollout_ready(dep, 2)[0], "cafe Deployment is Ready",
          derr or rollout_ready(dep, 2)[1], weight=1)
    ok, body = _probe_until(lambda: (lambda x: (x[0] == 200, x[1][:160] if x[0] is not None else x[1]))(
        http_get("http://127.0.0.1:30080/", timeout=4, headers={"Host": "cafe.labs.local"})), attempts=8)
    c.add(ok, "Ingress endpoint returns HTTP 200", body, weight=2)


def v17(c: Checks) -> None:
    backend, berr = kjson("deployment", "backend", "ckad-net")
    c.add(backend is not None, "Backend Deployment exists", berr or "found", weight=1)
    backend_labels = (backend or {}).get("spec", {}).get("template", {}).get("metadata", {}).get("labels", {}) or {}
    policies, perr = kjson_list("networkpolicy", ns="ckad-net")
    selecting = []
    for policy in policies:
        spec = policy.get("spec", {}) or {}
        if "Ingress" not in (spec.get("policyTypes") or []):
            continue
        psel = spec.get("podSelector", {}) or {}
        labels = psel.get("matchLabels") or {}
        if selector_matches(labels, backend_labels) and labels:
            selecting.append(policy)
    c.add(bool(selecting), "A NetworkPolicy selects the backend and covers Ingress",
          perr or f"{len(selecting)} matching policy(s)", weight=2)
    allow, allow_detail = _probe_until(
        lambda: _exec_http_ok("ckad-net", "frontend", "http://backend.ckad-net.svc.cluster.local/"),
        attempts=8, delay=1.0)
    c.add(allow, "frontend can reach backend on TCP 80", allow_detail, weight=2)
    deny, deny_detail = _probe_until(
        lambda: (lambda ok, text: (not ok, text))(*_exec_http_ok(
            "ckad-net", "outsider", "http://backend.ckad-net.svc.cluster.local/")),
        attempts=8, delay=1.0)
    c.add(deny, "outsider is blocked from backend on TCP 80", deny_detail, weight=3)


VALIDATORS = {i: globals()[f"v{i}"] for i in range(1, 18)}


def main() -> int:
    if len(sys.argv) != 2 or not sys.argv[1].isdigit() or int(sys.argv[1]) not in VALIDATORS:
        print(json.dumps({"passed": False, "checks": [{"ok": False, "name": "Usage",
              "detail": "validators.py <1-17>"}], "summary": "Invalid scenario id"}))
        return 2
    number = int(sys.argv[1])
    checks = Checks()
    try:
        VALIDATORS[number](checks)
        result = checks.result()
    except Exception as exc:
        result = {
            "passed": False,
            "checks": [{"ok": False, "name": "Validator error", "detail": f"{type(exc).__name__}: {exc}"}],
            "summary": "The validator could not complete",
            "trace": traceback.format_exc(limit=3),
            "pointsEarned": 0,
            "maxPoints": 1,
        }
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
