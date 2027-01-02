"""Shared reset and kubectl helpers for K8s Learning Labs seed scripts."""
from __future__ import annotations
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import yaml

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


def _wait_api_ready(timeout: int = 180) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        proc = subprocess.run([KUBECTL, "get", "--raw=/readyz"], env=ENV,
                              text=True, capture_output=True, timeout=15)
        if proc.returncode == 0:
            return True
        time.sleep(2)
    return False


def _encryption_provider_path(manifest: Path) -> tuple[str | None, dict | None]:
    try:
        data = yaml.safe_load(manifest.read_text()) or {}
        c0 = data.get("spec", {}).get("containers", [{}])[0]
        for arg in c0.get("command", []) or []:
            text = str(arg)
            if text.startswith("--encryption-provider-config="):
                return text.split("=", 1)[1], data
    except Exception:
        pass
    return None, None


def _rewrite_all_secrets() -> None:
    listing = kube("get", "secrets", "-A", "-o", "json", timeout=120)
    payload = json.loads(listing.stdout)
    items = payload.get("items") or []
    if not items:
        return
    batch = Path("/tmp/cksb-rewrite-secrets.json")
    batch.write_text(listing.stdout)
    proc = kube("replace", "-f", str(batch), timeout=180, check=False)
    if proc.returncode != 0:
        log("warning: batch Secret rewrite failed; retrying one at a time")
        for item in items:
            one = Path("/tmp/cksb-rewrite-one.json")
            one.write_text(json.dumps(item))
            kube("replace", "-f", str(one), timeout=40, check=False)
    for path in (batch, Path("/tmp/cksb-rewrite-one.json")):
        try:
            path.unlink()
        except OSError:
            pass


def _decrypt_secrets_to_identity(manifest: Path) -> bool:
    """If Secrets are encrypted with a candidate key, rewrite them as plaintext.

    The temporary provider list puts identity first (so writes are unencrypted)
    while keeping the candidate's decryption provider(s) after it (so existing
    aescbc/secretbox data can still be read). This avoids leaving undecryptable
    Secrets behind after the encryption flag is removed for the next lab.
    """
    enc_path, data = _encryption_provider_path(manifest)
    if not enc_path or data is None:
        return False
    cfg_path = Path(enc_path)
    if not cfg_path.is_file():
        return False
    if not _wait_api_ready(timeout=15):
        log("warning: API server is not Ready; skipping the encryption cleanup rewrite")
        return False
    try:
        cfg = yaml.safe_load(cfg_path.read_text()) or {}
        resources = []
        for res in cfg.get("resources", []) or []:
            providers = res.get("providers", []) or []
            rewritten = [{"identity": {}}]
            rewritten += [p for p in providers if isinstance(p, dict) and "identity" not in p]
            new_res = dict(res)
            new_res["providers"] = rewritten
            resources.append(new_res)
        if not resources:
            return False
        cleanup_cfg = {
            "apiVersion": cfg.get("apiVersion", "apiserver.config.k8s.io/v1"),
            "kind": "EncryptionConfiguration",
            "resources": resources,
        }
        # Write next to the candidate's file so it is inside the same mounted directory.
        cleanup_path = cfg_path.parent / "cleanup-identity.yaml"
        cleanup_path.write_text(yaml.safe_dump(cleanup_cfg, sort_keys=False))
        c0 = data["spec"]["containers"][0]
        new_cmd = []
        replaced = False
        for arg in c0.get("command", []) or []:
            if str(arg).startswith("--encryption-provider-config="):
                new_cmd.append("--encryption-provider-config=" + str(cleanup_path))
                replaced = True
            else:
                new_cmd.append(arg)
        if not replaced:
            return False
        c0["command"] = new_cmd
        tmp = manifest.with_name("kube-apiserver.yaml.decrypt")
        tmp.write_text(yaml.safe_dump(data, sort_keys=False))
        tmp.chmod(manifest.stat().st_mode & 0o7777)
        os.replace(tmp, manifest)
    except Exception as exc:
        log(f"warning: could not prepare the encryption cleanup config: {exc}")
        return False
    log("rewriting Secrets back to plaintext before disabling encryption at rest")
    time.sleep(10)
    if not _wait_api_ready():
        log("warning: API server did not become Ready with the cleanup encryption config")
        return False
    try:
        _rewrite_all_secrets()
    except Exception as exc:
        log(f"warning: could not rewrite all Secrets to plaintext: {exc}")
    return True


def restore_lab_baseline() -> None:
    """Undo cluster-component changes made by CKS B exercises.

    CKS B can change the kube-apiserver static Pod (anonymous auth, encryption
    at rest, ImagePolicyWebhook) and the kubelet config of labs-worker-1. The
    install script saved clean baselines; restore them before any new seed
    manipulates the API server or worker.
    """
    changed_api = False
    changed_kubelet = False
    base = Path("/opt/k8s-learning-lab/cks/base/kube-apiserver.yaml")
    manifest = Path("/etc/kubernetes/manifests/kube-apiserver.yaml")
    if base.exists():
        try:
            wanted = base.read_text()
            if manifest.exists() and manifest.read_text() != wanted:
                # First restore encrypted Secrets to plaintext while the
                # candidate's decryption key is still available.
                _decrypt_secrets_to_identity(manifest)
                log("restoring the baseline kube-apiserver manifest")
                tmp = manifest.with_name("kube-apiserver.yaml.restore")
                tmp.write_text(wanted)
                tmp.chmod(manifest.stat().st_mode & 0o7777)
                os.replace(tmp, manifest)
                changed_api = True
        except OSError as exc:
            log(f"warning: could not restore kube-apiserver manifest: {exc}")
    for directory in ("/etc/kubernetes/admission-control", "/etc/kubernetes/encryption"):
        shutil.rmtree(directory, ignore_errors=True)
    kubelet_base = Path("/opt/k8s-learning-lab/cksb/kubelet-worker-1-config.yaml")
    if kubelet_base.exists():
        try:
            current = subprocess.run(
                ["docker", "exec", "labs-worker-1", "cat", "/var/lib/kubelet/config.yaml"],
                text=True, capture_output=True, timeout=20)
            if current.returncode == 0 and current.stdout != kubelet_base.read_text():
                log("restoring the baseline kubelet config on labs-worker-1")
                subprocess.run(
                    ["docker", "exec", "-i", "labs-worker-1", "sh", "-c",
                     "cat > /var/lib/kubelet/config.yaml"],
                    input=kubelet_base.read_text(), text=True, capture_output=True,
                    timeout=20, check=True)
                subprocess.run(["docker", "exec", "labs-worker-1", "systemctl", "restart", "kubelet"],
                               text=True, capture_output=True, timeout=60, check=False)
                changed_kubelet = True
        except Exception as exc:
            log(f"warning: could not restore kubelet config: {exc}")
    if changed_api:
        # The static Pod needs a moment to restart; wait for the new API server
        # to serve requests before kubectl is used again.
        time.sleep(10)
        if not _wait_api_ready():
            raise SystemExit("timed out waiting for kube-apiserver after restoring the manifest")
    if changed_kubelet:
        kube("wait", "node/labs-worker-1", "--for=condition=Ready",
             "--timeout=150s", check=False, timeout=160)


def cleanup_learning_state() -> None:
    """Delete every previous exercise namespace and our cluster-scoped objects."""
    log("resetting practice namespaces and cluster-scoped state")
    restore_lab_baseline()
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
        for name in ("no-privileged", "no-privileged-binding", "trusted-repository", "trusted-repository-binding"):
            kube("delete", resource, name, "--ignore-not-found", check=False)
    for name in ("metrics-auditor-csr",):
        kube("delete", "csr", name, "--ignore-not-found", check=False)
    for resource, names in {
        "clusterrolebindings": ["anonymous-superuser", "platform-node-viewers", "contractor-admins", "deploy-bot-pods"],
        "clusterroles": ["node-inventory", "pod-deleter"],
        "crds": ["widgets.learning.labs", "compliancechecks.governance.labs"],
    }.items():
        for name in names:
            kube("delete", resource, name, "--ignore-not-found", check=False)
    # CoreDNS is not edited by most labs; remove the CKA B hosts entry if present.
    try:
        coredns = get_json("get", "configmap", "coredns", "-n", "kube-system")
        corefile = (coredns.get("data") or {}).get("Corefile", "")
        if "legacy.internal" in corefile:
            cleaned = "\n".join(x for x in corefile.splitlines()
                                 if "legacy.internal" not in x) + "\n"
            kube("patch", "configmap", "coredns", "-n", "kube-system",
                 "--type", "merge", "-p", json.dumps({"data": {"Corefile": cleaned}}), check=False)
    except Exception:
        pass
    kube("label", "nodes", "--all", "tier-", "--overwrite", check=False)
    kube("taint", "nodes", "--all", "dedicated-", check=False)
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
