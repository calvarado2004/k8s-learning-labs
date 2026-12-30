"""Shared reset and kubectl helpers for K8s Learning Labs seed scripts."""
from __future__ import annotations
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

KUBECTL = "/usr/bin/kubectl"
KUBECONFIG = "/etc/kubernetes/admin.conf"
ENV = {**os.environ, "KUBECONFIG": KUBECONFIG, "LANG": "C.UTF-8", "ETCDCTL_API": "3"}
PROTECTED_NAMESPACES = {
    "default", "kube-system", "kube-public", "kube-node-lease",
    "ingress-nginx", "nginx-gateway", "cilium-secrets", "metadata-access",
}


def log(message: str) -> None:
    print(f"\033[1;36m[labs:seed]\033[0m {message}", flush=True)


def run(args: list[str], *, input_text: str | None = None, timeout: int = 120,
        check: bool = True, env: dict | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        args, input=input_text, text=True, capture_output=True,
        timeout=timeout, env=env or ENV,
    )
    if check and proc.returncode != 0:
        sys.stderr.write(proc.stdout[-3000:])
        sys.stderr.write(proc.stderr[-3000:])
        raise SystemExit(f"command failed ({proc.returncode}): {' '.join(args[:5])}")
    return proc


def kube(*args: str, input_text: str | None = None, timeout: int = 120,
         check: bool = True) -> subprocess.CompletedProcess:
    return run([KUBECTL, *args], input_text=input_text, timeout=timeout, check=check)


def apply_yaml(text: str) -> None:
    proc = kube("apply", "-f", "-", input_text=text)
    if proc.stdout.strip():
        print(proc.stdout.strip())


def get_json(*args: str, timeout: int = 30) -> dict:
    proc = kube(*args, "-o", "json", timeout=timeout)
    return json.loads(proc.stdout)


def wait_rollout(name: str, namespace: str, timeout: int = 150) -> None:
    log(f"waiting for deployment/{name} in {namespace}")
    kube("rollout", "status", f"deployment/{name}", "-n", namespace, f"--timeout={timeout}s", timeout=timeout + 10)


def wait_pod(name: str, namespace: str, timeout: int = 120) -> None:
    kube("wait", "--for=condition=Ready", f"pod/{name}", "-n", namespace,
         f"--timeout={timeout}s", timeout=timeout + 10)


def write_tree(source: str, target: str) -> None:
    dest = Path(target)
    if dest.exists():
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source, dest)
    # Every exercise prompt has a stable place to write evidence/output files.
    for number in range(1, 18):
        (dest / f"{number:02d}").mkdir(parents=True, exist_ok=True)


def make_writable(path: str) -> None:
    run(["chmod", "-R", "a+rwX", path])


def cleanup_learning_state() -> None:
    """Delete every previous exercise namespace and our cluster-scoped objects."""
    log("resetting practice namespaces and cluster-scoped state")
    # Remove the AppArmor profile while its source file still exists.
    profile = Path("/opt/course/cks/08/meridian-readonly")
    if profile.exists():
        subprocess.run(["apparmor_parser", "-R", str(profile)], text=True, capture_output=True)
    # Delete all non-platform namespaces. This makes switching tracks deterministic.
    namespaces = [x["metadata"]["name"] for x in get_json("get", "namespaces")["items"]]
    doomed = [n for n in namespaces if n not in PROTECTED_NAMESPACES]
    if doomed:
        kube("delete", "namespace", *doomed, "--wait=false", "--ignore-not-found", timeout=60)
        for _ in range(240):
            remaining = {x["metadata"]["name"] for x in get_json("get", "namespaces")["items"]}
            if not (remaining & set(doomed)):
                break
            time.sleep(1)
        else:
            raise SystemExit("timed out waiting for old namespaces to terminate")
    for resource in ("persistentvolumes", "storageclasses", "runtimeclasses"):
        items = get_json("get", resource)["items"]
        names = [x["metadata"]["name"] for x in items]
        if names:
            kube("delete", resource, *names, "--ignore-not-found", timeout=60, check=False)
    for resource in ("validatingadmissionpolicies", "validatingadmissionpolicybindings"):
        for name in ("no-privileged", "no-privileged-binding"):
            kube("delete", resource, name, "--ignore-not-found", check=False)
    for resource, names in {
        "clusterrolebindings": ["anonymous-superuser", "platform-node-viewers"],
        "clusterroles": ["node-inventory"],
        "crds": ["widgets.learning.labs", "compliancechecks.governance.labs"],
    }.items():
        for name in names:
            kube("delete", resource, name, "--ignore-not-found", check=False)
    # CoreDNS is never edited by the new labs; no baseline restore is needed.
    kube("label", "nodes", "--all", "tier-", "--overwrite", check=False)
    # Remove the course trees; seed scripts copy fresh content from the repo.
    for tree in ("/course", "/opt/course"):
        shutil.rmtree(tree, ignore_errors=True)
    Path("/course").mkdir(parents=True, exist_ok=True)
    Path("/opt/course").mkdir(parents=True, exist_ok=True)
    # A local Falco rule added by an answer must not leak into a new attempt.
    Path("/etc/falco/falco_rules.local.yaml").parent.mkdir(parents=True, exist_ok=True)
    Path("/etc/falco/falco_rules.local.yaml").write_text("# Local Falco rules for K8s Learning Labs\n")


def set_ingress_nodeports(http: int, https: int | None = None) -> None:
    """Patch ingress-nginx Service nodePorts without assuming port array ordering."""
    svc = get_json("get", "service", "ingress-nginx-controller", "-n", "ingress-nginx")
    ports = svc["spec"]["ports"]
    patches = []
    for i, port in enumerate(ports):
        pname = str(port.get("name", ""))
        if pname.startswith("http") and "https" not in pname:
            patches.append({"op": "replace", "path": f"/spec/ports/{i}/nodePort", "value": http})
        elif pname.startswith("https") and https is not None:
            patches.append({"op": "replace", "path": f"/spec/ports/{i}/nodePort", "value": https})
    if patches:
        kube("patch", "service", "ingress-nginx-controller", "-n", "ingress-nginx",
             "--type=json", "-p", json.dumps(patches))


def create_namespaces(names: dict[str, dict[str, str] | None]) -> None:
    docs = ["apiVersion: v1", "kind: List", "items:"]
    for name, labels in names.items():
        docs += ["- apiVersion: v1", "  kind: Namespace", "  metadata:", f"    name: {name}"]
        if labels:
            docs.append("    labels:")
            for k, v in labels.items():
                docs.append(f"      {k}: {json.dumps(v)}")
    # A List gets plain apply behavior and keeps YAML indentation simple.
    text = "\n".join(docs) + "\n"
    kube("apply", "-f", "-", input_text=text)
