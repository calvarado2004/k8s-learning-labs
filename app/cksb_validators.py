#!/usr/bin/env python3
"""Validators for the 17 CKS B exercises in K8s Learning Labs."""
from __future__ import annotations

import base64
import json
import subprocess
import sys
import traceback

import yaml

from validators import (
    Checks, kube, kjson, kjson_list, file_text, load_yaml_all, http_get,
    same_quantity, selector_matches, pod_spec, first_container, container_named,
    docker, docker_inspect, can_i, command_string, pod_ready, rollout_ready,
    deployment_pods, _probe_until, _exec_http_ok,
)

COURSE = "/opt/course/cksb"
WORKER = "labs-worker-1"


def _sudo(*args: str, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(["sudo", "-n", *args], text=True, capture_output=True, timeout=timeout)


def _root_text(path: str) -> str | None:
    p = _sudo("cat", path)
    return p.stdout if p.returncode == 0 else None


def _flag_value(args: list, name: str):
    prefix = name + "="
    for arg in args or []:
        text = str(arg)
        if text.startswith(prefix):
            return text[len(prefix):]
    return None


def _api_ready() -> bool:
    return kube("get", "--raw=/readyz", timeout=15).returncode == 0


def _api_ready_wait(attempts: int = 25, delay: float = 2.0) -> bool:
    return _probe_until(lambda: (_api_ready(), ""), attempts=attempts, delay=delay)[0]


def _curl_status(url: str) -> str:
    p = subprocess.run(["curl", "-sk", "--max-time", "6", "-o", "/dev/null",
                        "-w", "%{http_code}", url],
                       text=True, capture_output=True, timeout=15)
    return (p.stdout or "").strip()


def _running_pods(dep: dict, ns: str) -> tuple[list, int, int]:
    pods = [p for p in deployment_pods(dep, ns)
            if not (p.get("metadata", {}) or {}).get("deletionTimestamp")]
    ready = sum(1 for p in pods if pod_ready(p))
    restarts = 0
    for pod in pods:
        for st in (pod.get("status", {}) or {}).get("containerStatuses", []) or []:
            restarts += int(st.get("restartCount") or 0)
    return pods, ready, restarts


def _jwt_payload(token: str) -> dict:
    parts = token.strip().split(".")
    segment = parts[1]
    segment += "=" * (-len(segment) % 4)
    return json.loads(base64.urlsafe_b64decode(segment))


def _root_yaml(path: str):
    text = _root_text(path)
    if text is None:
        return None, f"{path} is not readable"
    try:
        return yaml.safe_load(text), ""
    except Exception as exc:
        return None, str(exc)


def _pod_template(dep: dict) -> dict:
    return ((dep or {}).get("spec", {}) or {}).get("template", {}).get("spec", {}) or {}


# --------------------------------------------------------------------------- CKS B validators
def v1(c: Checks) -> None:
    ns = "cksb-net"
    policy, err = kjson("networkpolicy", "egress-guard", ns)
    c.add(policy is not None, "NetworkPolicy egress-guard exists in cksb-net", err or "found", weight=1)
    if policy:
        spec = policy.get("spec", {}) or {}
        sel = spec.get("podSelector") or {}
        c.add(not sel.get("matchLabels") and not sel.get("matchExpressions"),
              "Policy selects every Pod in cksb-net", f"podSelector={sel!r}", weight=1)
        c.add(set(spec.get("policyTypes") or []) == {"Egress"}, "Policy applies to Egress only",
              f"policyTypes={spec.get('policyTypes')!r}", weight=1)

        def _port(rule, proto, port):
            for p in rule.get("ports", []) or []:
                if str(p.get("protocol", "TCP")).upper() == proto and str(p.get("port")) == str(port):
                    return True
            return False

        dns_ok = False
        api_ok = False
        for rule in spec.get("egress", []) or []:
            for peer in rule.get("to", []) or []:
                ns_sel = (peer.get("namespaceSelector") or {}).get("matchLabels", {}) or {}
                if ns_sel.get("kubernetes.io/metadata.name") == "kube-system":
                    if _port(rule, "UDP", 53) and _port(rule, "TCP", 53):
                        dns_ok = True
                pod_sel = (peer.get("podSelector") or {}).get("matchLabels", {}) or {}
                if pod_sel.get("app") == "api" and not peer.get("namespaceSelector"):
                    if _port(rule, "TCP", 80):
                        api_ok = True
        c.add(dns_ok, "Egress allows DNS (UDP/TCP 53) to kube-system", "", weight=1)
        c.add(api_ok, "Egress allows TCP 80 to Pods labelled app=api in this namespace", "", weight=1)

    client_pods, cerr = kjson_list("pods", ns=ns, selector="app=client")
    api_pods, aerr = kjson_list("pods", ns=ns, selector="app=api")
    c.add(any(pod_ready(p) for p in client_pods), "client Pod is Running", cerr or "ready", weight=1)
    c.add(any(pod_ready(p) for p in api_pods), "api Pod is Running", aerr or "ready", weight=1)
    reachable, rdetail = _probe_until(
        lambda: _exec_http_ok(ns, "client", "http://api.cksb-net.svc.cluster.local/", "nginx"),
        attempts=8, delay=1.0)
    c.add(reachable, "client can reach api.cksb-net.svc.cluster.local", rdetail, weight=2)

    def blocked():
        p = kube("-n", ns, "exec", "deployment/client", "--", "wget", "-q", "-T", "3", "-O", "-",
                 "http://blocked.cksb-other.svc.cluster.local/", timeout=12)
        out = (p.stdout + p.stderr).strip()
        return p.returncode != 0 and "nginx" not in out.lower(), out[-160:]

    ok, detail = _probe_until(blocked, attempts=15, delay=1.0)
    c.add(ok, "Egress to blocked.cksb-other is denied", detail, weight=2)
    dns = kube("-n", ns, "exec", "deployment/client", "--", "nslookup",
               "kubernetes.default.svc.cluster.local", timeout=15)
    c.add(dns.returncode == 0, "Cluster DNS still resolves from client",
          (dns.stdout + dns.stderr)[-120:], weight=1)


def v2(c: Checks) -> None:
    proc = docker("exec", WORKER, "cat", "/var/lib/kubelet/config.yaml")
    c.add(proc.returncode == 0, "Kubelet config on labs-worker-1 is readable",
          (proc.stderr or "ok")[:120], weight=1)
    cfg = {}
    if proc.returncode == 0:
        try:
            cfg = yaml.safe_load(proc.stdout) or {}
        except Exception as exc:
            c.add(False, "Kubelet config parses as YAML", str(exc), weight=1)
            cfg = {}
    anon = (((cfg.get("authentication") or {}).get("anonymous") or {}).get("enabled"))
    c.add(anon is False, "authentication.anonymous.enabled is false", f"enabled={anon!r}", weight=2)
    mode = (cfg.get("authorization") or {}).get("mode")
    c.add(str(mode).lower() == "webhook", "authorization.mode is Webhook", f"mode={mode!r}", weight=2)
    node, nerr = kjson("node", WORKER)
    ready = False
    if node:
        ready = any(x.get("type") == "Ready" and x.get("status") == "True"
                    for x in node.get("status", {}).get("conditions", []) or [])
    c.add(ready, "Node labs-worker-1 is Ready", nerr or "ready", weight=1)
    ip_proc = docker("inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", WORKER)
    ips = [x for x in (ip_proc.stdout or "").split() if x]
    if ips:
        status = _curl_status(f"https://{ips[0]}:10250/healthz")
        c.add(status == "401", "Anonymous requests to the kubelet API are rejected",
              f"healthz HTTP {status}", weight=2)


def v3(c: Checks) -> None:
    text = _root_text("/etc/kubernetes/manifests/kube-apiserver.yaml")
    c.add(text is not None, "kube-apiserver manifest is readable", "", weight=1)
    flag = None
    if text:
        try:
            d = yaml.safe_load(text) or {}
            cmd = d.get("spec", {}).get("containers", [{}])[0].get("command", []) or []
            flag = _flag_value(cmd, "--anonymous-auth")
        except Exception as exc:
            c.add(False, "kube-apiserver manifest parses as YAML", str(exc), weight=1)
    c.add(str(flag).lower() == "false", "--anonymous-auth=false is set on kube-apiserver",
          f"value={flag!r}", weight=2)
    c.add(_api_ready_wait(), "The API server is Ready", "", weight=1)
    status = _curl_status("https://127.0.0.1:6443/api")
    c.add(status == "401", "Unauthenticated /api requests receive HTTP 401", f"HTTP {status}", weight=2)


def v4(c: Checks) -> None:
    crb, _ = kjson("clusterrolebinding", "deploy-bot-pods")
    c.add(crb is None, "ClusterRoleBinding deploy-bot-pods is deleted", "" if crb is None else "still exists", weight=2)
    rb, err = kjson("rolebinding", "deploy-bot-pods", "cksb-deploy")
    c.add(rb is not None, "RoleBinding deploy-bot-pods exists in cksb-deploy", err or "found", weight=1)
    if rb:
        ref = rb.get("roleRef") or {}
        c.add(ref.get("kind") == "ClusterRole" and ref.get("name") == "pod-deleter",
              "RoleBinding references ClusterRole pod-deleter", f"roleRef={ref!r}", weight=1)
        subjects = rb.get("subjects") or []
        ok = any(s.get("kind") == "ServiceAccount" and s.get("name") == "deploy-bot"
                 and s.get("namespace") == "cksb-rbac" for s in subjects)
        c.add(ok, "RoleBinding binds cksb-rbac/deploy-bot", f"subjects={subjects!r}", weight=1)
    user = "system:serviceaccount:cksb-rbac:deploy-bot"
    c.add(can_i("delete", "pods", namespace="cksb-deploy", user=user),
          "deploy-bot can delete Pods in cksb-deploy", "", weight=1)
    c.add(not can_i("delete", "pods", namespace="cksb-rbac", user=user),
          "deploy-bot cannot delete Pods in cksb-rbac", "", weight=1)
    c.add(not can_i("delete", "pods", namespace="kube-system", user=user),
          "deploy-bot cannot delete Pods in kube-system", "", weight=1)
    c.add(not can_i("delete", "pods", user=user), "deploy-bot has no cluster-wide Pod delete permission", "", weight=1)


def v5(c: Checks) -> None:
    role, err = kjson("role", "secret-reader", "cksb-rbac")
    c.add(role is not None, "Role secret-reader exists in cksb-rbac", err or "found", weight=1)
    if role:
        rules = role.get("rules") or []
        simple = False
        if len(rules) == 1:
            rule = rules[0] or {}
            simple = (set(rule.get("apiGroups") or []) == {""}
                      and set(rule.get("resources") or []) == {"secrets"}
                      and set(rule.get("resourceNames") or []) == {"payments-db"}
                      and set(rule.get("verbs") or []) == {"get"})
        c.add(simple, "Role grants only get on secret payments-db (resourceNames)",
              f"rules={rules!r}", weight=2)
    user = "system:serviceaccount:cksb-rbac:billing-bot"
    c.add(can_i("get", "secrets/payments-db", namespace="cksb-rbac", user=user),
          "billing-bot can get secret payments-db", "", weight=1)
    c.add(not can_i("get", "secrets/payroll-db", namespace="cksb-rbac", user=user),
          "billing-bot cannot get secret payroll-db", "", weight=1)
    c.add(not can_i("list", "secrets", namespace="cksb-rbac", user=user),
          "billing-bot cannot list Secrets", "", weight=1)
    rb, berr = kjson("rolebinding", "billing-bot-secrets", "cksb-rbac")
    bound = False
    if rb:
        ref = rb.get("roleRef") or {}
        bound = ref.get("name") == "secret-reader" and any(
            s.get("kind") == "ServiceAccount" and s.get("name") == "billing-bot"
            for s in rb.get("subjects") or [])
    c.add(bound, "RoleBinding billing-bot-secrets still binds billing-bot", berr or "bound", weight=1)


def v6(c: Checks) -> None:
    ns = "cksb-hardening"
    dep, err = kjson("deployment", "journal-writer", ns)
    c.add(dep is not None, "Deployment journal-writer exists", err or "found", weight=1)
    if not dep:
        return
    spec = _pod_template(dep)
    cont = container_named(spec, "writer") or first_container(spec)
    cont = cont or {}
    cctx = cont.get("securityContext") or {}
    pctx = spec.get("securityContext") or {}
    c.add(str(cont.get("image")) == "busybox:1.36", "Container image stays busybox:1.36",
          f"image={cont.get('image')!r}", weight=1)
    c.add(cctx.get("readOnlyRootFilesystem") is True, "Container keeps a read-only root filesystem", "", weight=2)
    c.add(cctx.get("allowPrivilegeEscalation") is False, "Container keeps allowPrivilegeEscalation: false", "", weight=1)
    drops = ((cctx.get("capabilities") or {}).get("drop") or [])
    c.add("ALL" in [str(x).upper() for x in drops], "Container keeps dropping ALL capabilities", "", weight=1)
    c.add(pctx.get("runAsNonRoot") is True, "Pod keeps runAsNonRoot: true", "", weight=1)
    prof = (pctx.get("seccompProfile") or {}).get("type")
    c.add(prof == "RuntimeDefault", "Pod keeps the RuntimeDefault seccomp profile", f"profile={prof!r}", weight=1)
    volumes = spec.get("volumes") or []
    vol = next((v for v in volumes if v.get("name") == "journal" and "emptyDir" in v), None)
    c.add(vol is not None, "A volume named journal of type emptyDir exists",
          f"volumes={[v.get('name') for v in volumes]}", weight=1)
    mounts = cont.get("volumeMounts") or []
    mount_ok = any(m.get("name") == "journal" and m.get("mountPath") == "/var/log/journal" for m in mounts)
    c.add(mount_ok, "Volume journal is mounted at /var/log/journal", f"mounts={mounts!r}", weight=2)
    def ready_check():
        ok_roll, detail = rollout_ready(dep, 1)
        pods, ready, _ = _running_pods(dep, ns)
        return ok_roll and ready > 0, f"{detail}; ready pods={ready}"

    ready_ok, rdetail = _probe_until(ready_check, attempts=10, delay=1.0)
    c.add(ready_ok, "journal-writer is Ready", rdetail, weight=2)
    tail = kube("-n", ns, "exec", "deployment/journal-writer", "--", "sh", "-c",
                "test -s /var/log/journal/run.log && tail -n 1 /var/log/journal/run.log", timeout=15)
    c.add(tail.returncode == 0 and bool(tail.stdout.strip()), "The Pod appends to /var/log/journal/run.log",
          (tail.stdout + tail.stderr).strip()[-120:], weight=1)


def v7(c: Checks) -> None:
    ns = "cksb-hardening"
    pod, err = kjson("pod", "seccomp-sandbox", ns)
    c.add(pod is not None, "Pod seccomp-sandbox exists in cksb-hardening", err or "found", weight=1)
    if not pod:
        return
    spec = pod.get("spec", {}) or {}
    cont = container_named(spec, "app")
    c.add(cont is not None, "Container app exists", "", weight=1)
    if cont:
        c.add(str(cont.get("image")) == "busybox:1.36", "Container uses busybox:1.36",
              f"image={cont.get('image')!r}", weight=1)
        cmd = command_string(cont)
        c.add("sleep 3600" in cmd, "Container command sleeps", cmd[:120], weight=1)
    node_ok = spec.get("nodeName") == WORKER or (spec.get("nodeSelector") or {}).get("kubernetes.io/hostname") == WORKER
    c.add(node_ok, "Pod is pinned to labs-worker-1", f"nodeName={spec.get('nodeName')!r}", weight=1)
    prof = ((spec.get("securityContext") or {}).get("seccompProfile") or {})
    c.add(prof.get("type") == "Localhost" and prof.get("localhostProfile") == "profiles/no-chmod.json",
          "Pod securityContext uses Localhost seccomp profiles/no-chmod.json", f"seccompProfile={prof!r}", weight=2)
    c.add(pod_ready(pod), "Pod seccomp-sandbox is Ready", "", weight=1)
    if pod_ready(pod) and pod.get("spec", {}).get("nodeName") == WORKER:
        p = kube("-n", ns, "exec", "seccomp-sandbox", "--", "sh", "-c",
                 "echo x > /tmp/seccomp-probe && chmod 600 /tmp/seccomp-probe", timeout=20)
        out = (p.stdout + p.stderr).strip()
        c.add(p.returncode != 0 and ("not permitted" in out.lower() or "operation not permitted" in out.lower()),
              "chmod is blocked inside the container", out[-160:], weight=3)


def v8(c: Checks) -> None:
    ns = "cksb-psa"
    ns_obj, err = kjson("namespace", ns)
    labels = ((ns_obj or {}).get("metadata") or {}).get("labels") or {}
    c.add(labels.get("pod-security.kubernetes.io/enforce") == "baseline",
          "Namespace enforces the baseline Pod Security profile",
          f"labels={labels.get('pod-security.kubernetes.io/enforce')!r}", weight=1)
    c.add(labels.get("pod-security.kubernetes.io/enforce-version") == "latest",
          "Baseline enforcement uses version latest",
          f"version={labels.get('pod-security.kubernetes.io/enforce-version')!r}", weight=1)
    dep, derr = kjson("deployment", "baseline-app", ns)
    c.add(dep is not None, "Deployment baseline-app exists", derr or "found", weight=1)
    if dep:
        cont = container_named(_pod_template(dep), "app") or first_container(_pod_template(dep)) or {}
        c.add(str(cont.get("image")) == "busybox:1.36", "baseline-app uses busybox:1.36",
              f"image={cont.get('image')!r}", weight=1)
        ok, detail = rollout_ready(dep, 1)
        c.add(ok, "baseline-app is Ready", detail, weight=2)
    normal = """apiVersion: v1
kind: Pod
metadata:
  name: baseline-ok-probe
  namespace: cksb-psa
spec:
  containers:
  - name: app
    image: busybox:1.36
    command: ["sh", "-c", "sleep 1"]
"""
    p_ok = kube("apply", "--dry-run=server", "-f", "-", stdin=normal, timeout=90)
    c.add(p_ok.returncode == 0, "A normal Pod is admitted in cksb-psa",
          (p_ok.stdout + p_ok.stderr)[-160:], weight=2)
    bad = """apiVersion: v1
kind: Pod
metadata:
  name: baseline-hostpath-probe
  namespace: cksb-psa
spec:
  containers:
  - name: app
    image: busybox:1.36
    command: ["sh", "-c", "sleep 1"]
  volumes:
  - name: host
    hostPath:
      path: /tmp
      type: Directory
"""
    p_bad = kube("apply", "--dry-run=server", "-f", "-", stdin=bad, timeout=90)
    out = (p_bad.stdout + p_bad.stderr).lower()
    c.add(p_bad.returncode != 0 and ("baseline" in out or "hostpath" in out or "podsecurity" in out),
          "A hostPath Pod is rejected by baseline admission", out[-200:], weight=3)


def v9(c: Checks) -> None:
    cfg, err = _root_yaml("/etc/kubernetes/encryption/encryption-config.yaml")
    c.add(cfg is not None, "EncryptionConfiguration exists at /etc/kubernetes/encryption/encryption-config.yaml",
          err or "found", weight=1)
    if isinstance(cfg, dict):
        c.add(cfg.get("kind") == "EncryptionConfiguration", "EncryptionConfiguration has the right kind",
              f"kind={cfg.get('kind')!r}", weight=1)
        res = next((r for r in cfg.get("resources", []) or [] if "secrets" in (r.get("resources") or [])), None)
        providers = (res or {}).get("providers") or []
        c.add(bool(providers) and "aescbc" in (providers[0] or {}),
              "aescbc is the first (write) provider for secrets", "", weight=2)
        c.add(any("identity" in (p or {}) for p in providers), "identity is kept as a fallback provider", "", weight=1)
        key = None
        if providers and isinstance(providers[0], dict):
            keys = ((providers[0].get("aescbc") or {}).get("keys") or [])
            if keys:
                key = keys[0].get("secret")
        key_ok = False
        if key:
            try:
                key_ok = len(base64.b64decode(key, validate=True)) == 32
            except Exception:
                key_ok = False
        c.add(key_ok, "The aescbc key decodes to 32 bytes", "", weight=1)
    manifest_text = _root_text("/etc/kubernetes/manifests/kube-apiserver.yaml")
    flag = None
    vol_ok = False
    mount_ok = False
    if manifest_text:
        try:
            d = yaml.safe_load(manifest_text) or {}
            c0 = d.get("spec", {}).get("containers", [{}])[0]
            cmd = c0.get("command", []) or []
            flag = _flag_value(cmd, "--encryption-provider-config")
            vols = d.get("spec", {}).get("volumes", []) or []
            names = {v.get("name") for v in vols
                     if (v.get("hostPath") or {}).get("path") == "/etc/kubernetes/encryption"}
            vol_ok = bool(names)
            mounts = c0.get("volumeMounts", []) or []
            mount_ok = any(m.get("name") in names and m.get("mountPath") == "/etc/kubernetes/encryption"
                           and m.get("readOnly") is True for m in mounts)
        except Exception:
            pass
    c.add(flag == "/etc/kubernetes/encryption/encryption-config.yaml",
          "kube-apiserver uses --encryption-provider-config with the expected path", f"flag={flag!r}", weight=2)
    c.add(vol_ok, "hostPath volume exposes /etc/kubernetes/encryption to kube-apiserver", "", weight=1)
    c.add(mount_ok, "The encryption directory is mounted read-only in kube-apiserver", "", weight=1)
    c.add(_api_ready_wait(), "The API server is Ready after enabling encryption", "", weight=1)
    secret, serr = kjson("secret", "ledger-token", "cksb-crypto")
    token_b64 = ((secret or {}).get("data") or {}).get("token")
    try:
        token = base64.b64decode(token_b64).decode() if token_b64 else ""
    except Exception:
        token = ""
    c.add(token == "ledger-secret-7731", "Secret ledger-token is still readable through kubectl",
          serr or f"value={token[:40]!r}", weight=2)
    cmdline = ("ETCDCTL_API=3 etcdctl --endpoints=https://127.0.0.1:2379 "
               "--cacert=/etc/kubernetes/pki/etcd/ca.crt --cert=/etc/kubernetes/pki/etcd/server.crt "
               "--key=/etc/kubernetes/pki/etcd/server.key get "
               "/registry/secrets/cksb-crypto/ledger-token --print-value-only | base64 -w0")
    ep = subprocess.run(["sudo", "-n", "bash", "-c", cmdline], text=True, capture_output=True, timeout=40)
    raw = b""
    try:
        if ep.returncode == 0 and ep.stdout.strip():
            raw = base64.b64decode(ep.stdout.strip())
    except Exception:
        raw = b""
    c.add(raw.startswith(b"k8s:enc:aescbc:v1:"), "etcd stores ledger-token encrypted with aescbc",
          (raw[:40].decode(errors="replace") if raw else (ep.stderr or "no value")[:160]), weight=3)
    c.add(bool(raw) and b"ledger-secret-7731" not in raw
          and base64.b64encode(b"ledger-secret-7731") not in raw,
          "etcd storage contains no plaintext token", "", weight=1)


def v10(c: Checks) -> None:
    ns = "cksb-tokens"
    dep, err = kjson("deployment", "vault-client", ns)
    c.add(dep is not None, "Deployment vault-client exists", err or "found", weight=1)
    if not dep:
        return
    spec = _pod_template(dep)
    c.add(spec.get("serviceAccountName") == "vault-reader", "Pod runs as ServiceAccount vault-reader",
          f"serviceAccountName={spec.get('serviceAccountName')!r}", weight=1)
    c.add(spec.get("automountServiceAccountToken") is False,
          "automountServiceAccountToken is false", "", weight=1)
    cont = container_named(spec, "client") or first_container(spec) or {}
    c.add(str(cont.get("image")) == "busybox:1.36", "Container client uses busybox:1.36",
          f"image={cont.get('image')!r}", weight=1)
    vol = None
    token_src = None
    for v in spec.get("volumes", []) or []:
        for src in ((v.get("projected") or {}).get("sources") or []):
            if "serviceAccountToken" in src:
                vol = v
                token_src = src.get("serviceAccountToken") or {}
                break
        if token_src:
            break
    c.add(token_src is not None, "A projected serviceAccountToken volume exists", "", weight=1)
    if token_src:
        c.add(token_src.get("audience") == "vault.labs.local", "Projected token audience is vault.labs.local",
              f"audience={token_src.get('audience')!r}", weight=1)
        try:
            exp = int(token_src.get("expirationSeconds"))
        except Exception:
            exp = None
        c.add(exp == 600, "Projected token expirationSeconds is 600", f"expirationSeconds={exp!r}", weight=1)
        c.add(token_src.get("path") == "vault-token", "Projected token path is vault-token",
              f"path={token_src.get('path')!r}", weight=1)
    mounts = cont.get("volumeMounts") or []
    c.add(any(m.get("mountPath") == "/var/run/secrets/tokens"
              and (vol is None or m.get("name") == vol.get("name")) for m in mounts),
          "Projected token volume is mounted at /var/run/secrets/tokens", "", weight=1)
    ok, detail = rollout_ready(dep, 1)
    c.add(ok, "Deployment vault-client is Ready", detail, weight=1)
    tok = kube("-n", ns, "exec", "deployment/vault-client", "--", "cat",
               "/var/run/secrets/tokens/vault-token", timeout=20)
    payload = None
    if tok.returncode == 0:
        try:
            payload = _jwt_payload(tok.stdout)
        except Exception:
            payload = None
    c.add(payload is not None, "The projected token file exists and is a JWT",
          (tok.stdout + tok.stderr).strip()[:100], weight=2)
    if isinstance(payload, dict):
        aud = payload.get("aud")
        aud = aud if isinstance(aud, list) else [aud]
        c.add("vault.labs.local" in aud, "Token aud claim is vault.labs.local", f"aud={aud!r}", weight=2)
        c.add(payload.get("sub") == "system:serviceaccount:cksb-tokens:vault-reader",
              "Token subject is the vault-reader ServiceAccount", f"sub={payload.get('sub')!r}", weight=1)
        try:
            exp, iat = int(payload.get("exp")), int(payload.get("iat"))
            delta = exp - iat
        except Exception:
            delta = None
        c.add(delta is not None and 540 <= delta <= 660, "Token lifetime is about 600 seconds",
              f"exp-iat={delta!r}", weight=1)
    no_default = kube("-n", ns, "exec", "deployment/vault-client", "--", "sh", "-c",
                      "test ! -e /var/run/secrets/kubernetes.io/serviceaccount/token", timeout=15)
    c.add(no_default.returncode == 0, "The default API token is not mounted", "", weight=2)


def v11(c: Checks) -> None:
    ns = "cksb-micro"
    policy, err = kjson("networkpolicy", "ledger-from-app", ns)
    c.add(policy is not None, "NetworkPolicy ledger-from-app exists in cksb-micro", err or "found", weight=1)
    if policy:
        spec = policy.get("spec", {}) or {}
        sel = (spec.get("podSelector") or {}).get("matchLabels", {}) or {}
        c.add(sel.get("app") == "ledger", "Policy selects app=ledger", f"selector={sel!r}", weight=1)
        c.add(set(spec.get("policyTypes") or []) == {"Ingress"}, "Policy applies to Ingress only",
              f"policyTypes={spec.get('policyTypes')!r}", weight=1)
        good = False
        for rule in spec.get("ingress", []) or []:
            ports_ok = any(str(p.get("protocol", "TCP")).upper() == "TCP" and str(p.get("port")) == "80"
                           for p in rule.get("ports", []) or [])
            for peer in rule.get("from", []) or []:
                pod_sel = (peer.get("podSelector") or {}).get("matchLabels", {}) or {}
                ns_sel = (peer.get("namespaceSelector") or {}).get("matchLabels", {}) or {}
                same_ns = not peer.get("namespaceSelector") or ns_sel.get("kubernetes.io/metadata.name") == ns
                if pod_sel.get("app") == "app" and same_ns and ports_ok:
                    good = True
        c.add(good, "Ingress allows TCP 80 only from app=app in this namespace", "", weight=2)
    dep, derr = kjson("deployment", "ledger", ns)
    c.add(dep is not None, "Deployment ledger exists", derr or "found", weight=1)
    if dep:
        ok, detail = rollout_ready(dep, 1)
        c.add(ok, "ledger is Ready", detail, weight=1)
    allowed, adetail = _probe_until(
        lambda: _exec_http_ok(ns, "app-client", "http://ledger.cksb-micro.svc.cluster.local/", "nginx"),
        attempts=8, delay=1.0)
    c.add(allowed, "app-client can reach ledger", adetail, weight=2)

    def blocked(deploy: str, namespace: str):
        p = kube("-n", namespace, "exec", f"deployment/{deploy}", "--", "wget", "-q", "-T", "2", "-O", "-",
                 "http://ledger.cksb-micro.svc.cluster.local/", timeout=12)
        out = (p.stdout + p.stderr).strip()
        return p.returncode != 0 and "nginx" not in out.lower(), out[-140:]

    ok, detail = _probe_until(lambda: blocked("intruder", ns), attempts=20, delay=1.0)
    c.add(ok, "intruder in the same namespace is denied", detail, weight=2)
    ok, detail = _probe_until(lambda: blocked("partner", "cksb-partner"), attempts=20, delay=1.0)
    c.add(ok, "partner in another namespace is denied", detail, weight=2)


def v12(c: Checks) -> None:
    ns = "cksb-credentials"
    secret, serr = kjson("secret", "payments-db", ns)
    pw = ""
    data = (secret or {}).get("data") or {}
    if data.get("password"):
        try:
            pw = base64.b64decode(data["password"]).decode().rstrip("\n")
        except Exception:
            pw = ""
    c.add(secret is not None and pw == "s3cr3t-db-pass",
          "Secret payments-db has key password with the expected value", serr or f"value={pw[:40]!r}", weight=2)
    dep, err = kjson("deployment", "payments-api", ns)
    c.add(dep is not None, "Deployment payments-api exists", err or "found", weight=1)
    if not dep:
        return
    spec = _pod_template(dep)
    cont = container_named(spec, "api") or first_container(spec) or {}
    env = {e.get("name"): e for e in cont.get("env", []) or [] if isinstance(e, dict)}
    entry = env.get("DB_PASSWORD") or {}
    ref = ((entry.get("valueFrom") or {}).get("secretKeyRef") or {})
    c.add(ref.get("name") == "payments-db" and ref.get("key") == "password"
          and "value" not in entry,
          "DB_PASSWORD is sourced from secretKeyRef payments-db/password", f"env={entry!r}", weight=2)
    literal = False
    for e in cont.get("env", []) or []:
        if isinstance(e, dict) and str(e.get("value")) == "s3cr3t-db-pass":
            literal = True
    for text in [command_string(cont)] + [str(e.get("value")) for e in cont.get("env", []) or [] if isinstance(e, dict)]:
        if "s3cr3t-db-pass" in (text or ""):
            literal = True
    c.add(not literal, "The hardcoded password no longer appears in the container spec", "", weight=2)
    ok, detail = rollout_ready(dep, 1)
    c.add(ok, "payments-api is Ready", detail, weight=1)
    envp = kube("-n", ns, "exec", "deployment/payments-api", "--", "printenv", "DB_PASSWORD", timeout=15)
    c.add(envp.returncode == 0 and envp.stdout.strip() == "s3cr3t-db-pass",
          "printenv DB_PASSWORD returns the expected password", (envp.stdout + envp.stderr).strip()[-100:], weight=2)


def v13(c: Checks) -> None:
    ns = "cksb-supply"
    source, serr = kjson("deployment", "source-app", ns)
    c.add(source is not None, "Deployment source-app still exists", serr or "found", weight=1)
    digest = None
    if source:
        for pod in deployment_pods(source, ns):
            for st in (pod.get("status", {}) or {}).get("containerStatuses", []) or []:
                iid = st.get("imageID") or ""
                if "@" in iid:
                    digest = iid.split("@", 1)[1]
                    break
            if digest:
                break
        src_img = ((container_named(_pod_template(source), "app") or first_container(_pod_template(source)) or {})
                   .get("image"))
        c.add(str(src_img) == "busybox:1.36", "source-app still uses the original busybox:1.36 image",
              f"image={src_img!r}", weight=1)
    c.add(digest is not None, "Running source-app Pod reports an image digest", f"digest={digest!r}", weight=1)
    dep, err = kjson("deployment", "pinned-app", ns)
    c.add(dep is not None, "Deployment pinned-app exists", err or "found", weight=1)
    if not dep:
        return
    cont = container_named(_pod_template(dep), "app") or first_container(_pod_template(dep)) or {}
    image = str(cont.get("image") or "")
    c.add(bool(digest) and image.endswith("@" + digest), "pinned-app references the running image digest",
          f"image={image!r}, expected=@{digest}", weight=3)
    c.add("@sha256:" in image, "pinned-app image is pinned by SHA-256 digest", image, weight=1)
    ok, detail = rollout_ready(dep, 1)
    pods, ready, _ = _running_pods(dep, ns)
    c.add(ok and ready > 0, "pinned-app is Ready", f"{detail}; ready pods={ready}", weight=2)


def v14(c: Checks) -> None:
    policy, err = kjson("validatingadmissionpolicy", "trusted-repository")
    c.add(policy is not None, "ValidatingAdmissionPolicy trusted-repository exists", err or "found", weight=1)
    binding, berr = kjson("validatingadmissionpolicybinding", "trusted-repository-binding")
    c.add(binding is not None, "ValidatingAdmissionPolicyBinding trusted-repository-binding exists",
          berr or "found", weight=1)
    if policy:
        spec = policy.get("spec", {}) or {}
        rules = ((spec.get("matchConstraints") or {}).get("resourceRules") or [])
        c.add(any("pods" in (r.get("resources") or [])
                  and {"CREATE", "UPDATE"} <= {str(x).upper() for x in (r.get("operations") or [])}
                  for r in rules),
              "Policy matches v1 Pod CREATE and UPDATE", f"rules={rules!r}", weight=1)
        text = json.dumps(spec.get("validations", []))
        c.add("busybox:1.36" in text and "containers" in text,
              "Validation expression restricts containers to busybox:1.36", "", weight=1)
    if binding:
        bspec = binding.get("spec", {}) or {}
        c.add(bspec.get("policyName") == "trusted-repository", "Binding references trusted-repository", "", weight=1)
        c.add("Deny" in (bspec.get("validationActions") or []), "Validation action includes Deny", "", weight=1)
        c.add((((bspec.get("matchResources") or {}).get("namespaceSelector") or {})
               .get("matchLabels", {}) or {}).get("supplychain") == "enforce",
              "Binding matches supplychain=enforce namespaces", "", weight=1)
    good = """apiVersion: v1
kind: Pod
metadata:
  name: allowlist-ok-probe
  namespace: cksb-admission
spec:
  containers:
  - name: app
    image: busybox:1.36
    command: ["sh", "-c", "sleep 1"]
"""
    bad = good.replace("allowlist-ok-probe", "allowlist-bad-probe").replace(
        "image: busybox:1.36", "image: nginx:1.30.9")
    p_ok = kube("apply", "--dry-run=server", "-f", "-", stdin=good, timeout=120)
    c.add(p_ok.returncode == 0, "A Pod using busybox:1.36 is admitted",
          (p_ok.stdout + p_ok.stderr)[-160:], weight=2)
    def denied_probe():
        p_bad = kube("apply", "--dry-run=server", "-f", "-", stdin=bad, timeout=120)
        text = (p_bad.stdout + p_bad.stderr).lower()
        ok = (p_bad.returncode != 0
              and ("trusted-repository" in text or "only the approved image" in text
                   or "denied request" in text))
        return ok, text[-220:]

    denied_ok, denied_detail = _probe_until(denied_probe, attempts=25, delay=1.0)
    c.add(denied_ok, "A Pod using nginx:1.30.9 is rejected by the policy", denied_detail, weight=3)


def v15(c: Checks) -> None:
    ns = "cksb-imagepolicy"
    manifest_text = _root_text("/etc/kubernetes/manifests/kube-apiserver.yaml")
    c.add(manifest_text is not None, "kube-apiserver manifest is readable", "", weight=1)
    if not manifest_text:
        return
    try:
        d = yaml.safe_load(manifest_text) or {}
    except Exception as exc:
        c.add(False, "kube-apiserver manifest parses as YAML", str(exc), weight=1)
        return
    c0 = d.get("spec", {}).get("containers", [{}])[0]
    cmd = c0.get("command", []) or []
    enable = _flag_value(cmd, "--enable-admission-plugins") or ""
    enabled = [x.strip() for x in enable.split(",") if x.strip()]
    c.add("ImagePolicyWebhook" in enabled, "ImagePolicyWebhook is enabled on kube-apiserver",
          f"plugins={enabled!r}", weight=2)
    adm_flag = _flag_value(cmd, "--admission-control-config-file")
    adm_text = _root_text(adm_flag) if adm_flag else None
    adm = None
    if adm_text:
        try:
            adm = yaml.safe_load(adm_text)
        except Exception:
            adm = None
    plugin = None
    if isinstance(adm, dict):
        plugin = next((p for p in adm.get("plugins", []) or []
                       if isinstance(p, dict) and p.get("name") == "ImagePolicyWebhook"), None)
    c.add(isinstance(adm, dict) and adm.get("kind") == "AdmissionConfiguration" and plugin is not None,
          "admission-control-config-file is an AdmissionConfiguration with ImagePolicyWebhook",
          f"path={adm_flag!r}", weight=2)
    image_policy = None
    if plugin:
        if plugin.get("path"):
            ip_text = _root_text(plugin["path"])
            if ip_text:
                try:
                    image_policy = yaml.safe_load(ip_text)
                except Exception:
                    image_policy = None
        elif isinstance(plugin.get("configuration"), dict):
            image_policy = plugin.get("configuration")
    image_policy = (image_policy or {}).get("imagePolicy", image_policy) if isinstance(image_policy, dict) else None
    kubeconfig = None
    if isinstance(image_policy, dict) and image_policy.get("kubeConfigFile"):
        kc_text = _root_text(image_policy["kubeConfigFile"])
        if kc_text:
            try:
                kubeconfig = yaml.safe_load(kc_text)
            except Exception:
                kubeconfig = None
    server = ""
    try:
        server = kubeconfig["clusters"][0]["cluster"]["server"]
    except Exception:
        server = ""
    c.add("127.0.0.1:18080" in server and server.rstrip("/").endswith("/scan"),
          "Image policy kubeconfig points at the preloaded scanner", f"server={server!r}", weight=2)
    vols = d.get("spec", {}).get("volumes", []) or []
    names = {v.get("name") for v in vols
             if (v.get("hostPath") or {}).get("path") == "/etc/kubernetes/admission-control"}
    mounts = c0.get("volumeMounts", []) or []
    c.add(bool(names) and any(m.get("name") in names
                             and m.get("mountPath") == "/etc/kubernetes/admission-control"
                             and m.get("readOnly") is True for m in mounts),
          "Admission-control directory is mounted read-only in kube-apiserver", "", weight=2)
    c.add(_api_ready_wait(), "The API server is Ready with ImagePolicyWebhook enabled", "", weight=1)

    # Direct admission probes against this API server.
    deny_name = "cksb-webhook-deny-probe"
    allow_name = "cksb-webhook-allow-probe"
    kube("-n", ns, "delete", "pod", deny_name, "--ignore-not-found", timeout=30)
    p_deny = kube("-n", ns, "run", deny_name, "--image=nginx:1.14.2", "--restart=Never",
                  "--command", "--", "sleep", "1", timeout=150)
    dout = p_deny.stdout + p_deny.stderr
    c.add(p_deny.returncode != 0 and "image policy webhook" in dout.lower()
          and "nginx:1.14.2" in dout and "critical" in dout.lower(),
          "A Pod using nginx:1.14.2 is rejected by the image policy webhook",
          dout[-240:], weight=3)
    if p_deny.returncode == 0:
        kube("-n", ns, "delete", "pod", deny_name, "--ignore-not-found", "--wait=false", timeout=30)
    kube("-n", ns, "delete", "pod", allow_name, "--ignore-not-found", timeout=30)
    p_allow = kube("-n", ns, "run", allow_name, "--image=busybox:1.36", "--restart=Never",
                   "--command", "--", "sleep", "30", timeout=150)
    c.add(p_allow.returncode == 0, "A Pod using busybox:1.36 is still admitted",
          (p_allow.stdout + p_allow.stderr)[-200:], weight=2)
    kube("-n", ns, "delete", "pod", allow_name, "--ignore-not-found", "--wait=false", timeout=30)
    dep, derr = kjson("deployment", "legacy-web", ns)
    image = ""
    if dep:
        image = str((container_named(_pod_template(dep), "web") or first_container(_pod_template(dep)) or {})
                    .get("image") or "")
    c.add(dep is not None and image == "nginx:1.14.2",
          "Deployment legacy-web exists and uses nginx:1.14.2", derr or f"image={image!r}", weight=1)
    events, eerr = kjson_list("events", ns=ns)
    found = False
    for event in events:
        msg = str(event.get("message") or "")
        if ("image policy webhook" in msg.lower() and "nginx:1.14.2" in msg
                and "critical" in msg.lower()):
            found = True
            break
    c.add(found, "The denial reason is recorded in the namespace Events",
          eerr or ("found" if found else "no image-policy denial Event found"), weight=3)


def v16(c: Checks) -> None:
    text = _root_text("/etc/falco/falco_rules.local.yaml")
    c.add(text is not None and bool(text.strip()), "Falco local rules file is readable", "", weight=1)
    if not text:
        return
    try:
        data = yaml.safe_load(text)
    except Exception as exc:
        c.add(False, "Falco local rules file is valid YAML", str(exc), weight=2)
        return
    rules = data if isinstance(data, list) else []
    rule = next((r for r in rules if isinstance(r, dict) and r.get("rule") == "Shell Spawned in Container"), None)
    c.add(rule is not None, "Rule 'Shell Spawned in Container' exists", f"rules={len(rules)}", weight=2)
    if not rule:
        return
    c.add(rule.get("priority") == "WARNING", "Rule priority is WARNING", f"priority={rule.get('priority')!r}", weight=1)
    cond = str(rule.get("condition", ""))
    low = cond.lower()
    cond_ok = ("container" in low and any(x in low for x in ("bash", "sh", "ash", "dash"))
               and ("spawned_process" in low or "execve" in low or "evt.type" in low))
    c.add(cond_ok, "Condition detects shell execution inside a container", f"condition={cond[:180]!r}", weight=2)
    tags = rule.get("tags") or []
    try:
        tagset = {str(x) for x in tags}
    except Exception:
        tagset = set()
    c.add({"container", "shell", "mitre_execution"} <= tagset,
          "Tags include container, shell and mitre_execution", f"tags={tags!r}", weight=1)
    out = str(rule.get("output", ""))
    c.add(("%container.name" in out or "container=" in out) and ("%proc.name" in out or "process=" in out),
          "Output mentions the container name and process name", f"output={out[:140]!r}", weight=1)


def v17(c: Checks) -> None:
    text, err = file_text(f"{COURSE}/17/secret.txt")
    c.add(text is not None, "secret.txt exists", err or "found", weight=1)
    c.add(text is not None and text.strip() == "ledger-db",
          "The answer is the Secret read by night-operator",
          ("value=" + (text or "").strip()[:80]) if text else "missing", weight=3)


VALIDATORS = {i: globals()[f"v{i}"] for i in range(1, 18)}


def main() -> int:
    if len(sys.argv) != 2 or not sys.argv[1].isdigit() or int(sys.argv[1]) not in VALIDATORS:
        print(json.dumps({"passed": False, "checks": [{"ok": False, "name": "Usage",
              "detail": "cksb_validators.py <1-17>"}], "summary": "Invalid scenario id"}))
        return 2
    number = int(sys.argv[1])
    checks = Checks()
    try:
        VALIDATORS[number](checks)
        result = checks.result()
    except Exception as exc:
        result = {"passed": False,
                  "checks": [{"ok": False, "name": "Validator error", "detail": f"{type(exc).__name__}: {exc}"}],
                  "summary": "The validator could not complete",
                  "trace": traceback.format_exc(limit=3), "pointsEarned": 0, "maxPoints": 1}
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
