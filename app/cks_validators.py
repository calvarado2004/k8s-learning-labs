#!/usr/bin/env python3
"""Validators for the 17 original CKS exercises in K8s Learning Labs."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

import yaml

from validators import (
    Checks, kube, kjson, kjson_list, file_text, load_yaml_all, http_get,
    same_quantity, selector_matches, pod_spec, first_container, container_named,
    docker, docker_inspect, can_i, command_string, pod_ready, rollout_ready, _probe_until,
)

COURSE = "/opt/course/cks"
WORKER = "labs-worker-1"


def _sudo(*args: str, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(["sudo", "-n", *args], text=True, capture_output=True, timeout=timeout)


def _root_text(path: str) -> str | None:
    p = subprocess.run(["sudo", "-n", "cat", path], text=True, capture_output=True, timeout=20)
    return p.stdout if p.returncode == 0 else None


def _cidr_values(items: list | None) -> list[str]:
    values = []
    for item in items or []:
        if isinstance(item, dict):
            cidr = item.get("cidr")
            if cidr:
                values.append(str(cidr))
        else:
            values.append(str(item))
    return values


def _port_matches(to_ports: list | None, port_number: str, protocol: str = "TCP") -> bool:
    for block in to_ports or []:
        for port in block.get("ports", []) or []:
            if str(port.get("port")) == str(port_number) and str(port.get("protocol", "TCP")).upper() == protocol.upper():
                return True
    return False


def _on_node(spec: dict, node: str) -> bool:
    if spec.get("nodeName") == node:
        return True
    return (spec.get("nodeSelector") or {}).get("kubernetes.io/hostname") == node


def _probe_host(url: str, host: str) -> bool:
    p = subprocess.run(["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "--max-time", "4",
                        "-k", "--resolve", f"{host}:31443:127.0.0.1", url],
                       text=True, capture_output=True, timeout=10)
    return p.stdout.strip() == "200"


def _pod_security_ok(c: Checks, spec: dict, label: str = "", weight: float = 1.0) -> None:
    sctx = spec.get("securityContext") or {}
    c.add(sctx.get("runAsNonRoot") is True, f"{label}runAsNonRoot is true", "", weight=weight)
    for cont in spec.get("containers", []) or []:
        cs = cont.get("securityContext") or {}
        c.add(cs.get("allowPrivilegeEscalation") is False,
              f"Container {cont.get('name')} disables privilege escalation", "", weight=weight)
        drops = (cs.get("capabilities") or {}).get("drop") or []
        c.add("ALL" in [str(x).upper() for x in drops], f"Container {cont.get('name')} drops ALL capabilities", "", weight=weight)
        prof = (cs.get("seccompProfile") or sctx.get("seccompProfile") or {}).get("type")
        c.add(prof == "RuntimeDefault", f"Container {cont.get('name')} uses RuntimeDefault seccomp", "", weight=weight)


# --------------------------------------------------------------------------- CKS validators
def v1(c: Checks) -> None:
    policy, err = kjson("ciliumnetworkpolicy", "metadata-deny", "cks-net")
    c.add(policy is not None, "CiliumNetworkPolicy metadata-deny exists", err or "found", weight=1)
    if policy:
        spec = policy.get("spec", {}) or {}
        sel = (spec.get("endpointSelector") or {}).get("matchLabels") or {}
        c.add(sel.get("app") == "client", "Policy selects the metadata-client Pods",
              f"endpointSelector={spec.get('endpointSelector')!r}", weight=1)
        allow_ok = False
        for rule in spec.get("egress", []) or []:
            if "0.0.0.0/0" in _cidr_values(rule.get("toCIDR") or rule.get("toCIDRSet") or []):
                allow_ok = True
        c.add(allow_ok, "Egress allows general traffic (0.0.0.0/0)", "needed to keep DNS and other ports working", weight=1)
        deny_ok = any("192.168.100.21" in [x.rstrip("/32") for x in _cidr_values(r.get("toCIDR") or r.get("toCIDRSet") or [])]
                      and _port_matches(r.get("toPorts"), "9055") for r in (spec.get("egressDeny") or []))
        c.add(deny_ok, "egressDeny targets 192.168.100.21 TCP 9055", "", weight=2)
    pod, perr = kjson("pod", "metadata-client", "cks-net")
    c.add(pod is not None and pod_ready(pod), "metadata-client is still Running", perr or "ready", weight=1)
    def blocked():
        p = kube("-n", "cks-net", "exec", "metadata-client", "--", "wget", "-q", "-T", "2", "-O", "-",
                 "http://192.168.100.21:9055", timeout=12)
        return p.returncode != 0 and "metadata server" not in p.stdout, (p.stdout + p.stderr)[-140:]
    b = _probe_until(blocked, attempts=8, delay=1)
    c.add(b[0], "Port 9055 on the metadata IP is blocked", b[1], weight=2)
    p9099 = kube("-n", "cks-net", "exec", "metadata-client", "--", "wget", "-q", "-T", "3", "-O", "-",
                 "http://192.168.100.21:9099", timeout=12)
    c.add(p9099.returncode == 0 and "other server" in p9099.stdout, "Port 9099 on the metadata IP remains reachable",
          (p9099.stdout + p9099.stderr)[-140:], weight=2)
    dns = kube("-n", "cks-net", "exec", "metadata-client", "--", "nslookup", "kubernetes.default.svc.cluster.local", timeout=15)
    c.add(dns.returncode == 0, "Cluster DNS still resolves", (dns.stdout + dns.stderr)[-120:], weight=1)


def v2(c: Checks) -> None:
    secret, err = kjson("secret", "hello-tls", "cks-tls")
    c.add(secret is not None, "TLS Secret hello-tls exists", err or "found", weight=1)
    ingress, ierr = kjson("ingress", "hello", "cks-tls")
    c.add(ingress is not None, "Ingress hello exists", ierr or "found", weight=1)
    if secret:
        c.add(secret.get("type") == "kubernetes.io/tls", "Secret type is kubernetes.io/tls",
              f"type={secret.get('type')!r}", weight=1)
        data = secret.get("data", {}) or {}
        c.add(all(k in data for k in ("tls.crt", "tls.key")), "Secret contains tls.crt and tls.key", "", weight=1)
        try:
            cert = Path(f"{COURSE}/02/tls.crt").read_bytes()
            key = Path(f"{COURSE}/02/tls.key").read_bytes()
            c.add(base64.b64decode(data.get("tls.crt", "")) == cert and base64.b64decode(data.get("tls.key", "")) == key,
                  "Secret data matches the supplied certificate and key", "", weight=2)
        except Exception:
            c.add(False, "Secret data matches the supplied certificate and key", "could not compare files", weight=2)
    if ingress:
        spec = ingress.get("spec", {}) or {}
        ann = ingress.get("metadata", {}).get("annotations", {}) or {}
        cls = spec.get("ingressClassName") or ann.get("kubernetes.io/ingress.class")
        c.add(cls == "nginx", "Ingress uses class nginx", f"class={cls!r}", weight=1)
        c.add(any("secure.labs.local" in (t.get("hosts") or []) and t.get("secretName") == "hello-tls"
                  for t in (spec.get("tls") or [])), "Ingress TLS block uses secure.labs.local and hello-tls",
              f"tls={spec.get('tls')}", weight=2)
        found = False
        for rule in spec.get("rules", []) or []:
            if rule.get("host") != "secure.labs.local":
                continue
            for p in ((rule.get("http") or {}).get("paths") or []):
                backend = p.get("backend", {}).get("service", {})
                port = backend.get("port", {})
                if p.get("path") == "/" and p.get("pathType") == "Prefix" and backend.get("name") == "hello" and port.get("number") == 80:
                    found = True
        c.add(found, "Host secure.labs.local routes / to hello:80", "", weight=2)
    if ingress and secret:
        hello = kjson("deployment", "hello", "cks-tls")[0]
        c.add(hello is not None and rollout_ready(hello, 2)[0], "hello Deployment is Ready",
              rollout_ready(hello, 2)[1] if hello else "missing", weight=1)
        got = _probe_until(lambda: (_probe_host("https://secure.labs.local:31443/", "secure.labs.local"), "curl HTTPS"),
                           attempts=10, delay=1.0)
        c.add(got[0], "HTTPS endpoint returns HTTP 200 with the ingress certificate", "", weight=2)


def v3(c: Checks) -> None:
    text, err = file_text(f"{COURSE}/03/kube-bench.json")
    c.add(text is not None and bool(text.strip()), "kube-bench report exists", err or "found", weight=1)
    if not text:
        return
    try:
        start = text.find("{")
        data = json.loads(text[start:] if start >= 0 else text)
        c.add(isinstance(data, dict) and isinstance(data.get("Controls"), list) and len(data["Controls"]) > 0,
              "Report parses as kube-bench JSON with Controls", f"keys={list(data)[:8] if isinstance(data, dict) else type(data).__name__}", weight=2)
        dump = json.dumps(data).lower()
        c.add("control plane" in dump and ("kube-apiserver" in dump or "kubelet" in dump),
              "Report covers control-plane checks", f"bytes={len(text)}", weight=1)
        c.add('"fail"' in dump or '"pass"' in dump or '"worst"' in dump,
              "Report includes check results", "", weight=1)
    except Exception as exc:
        c.add(False, "Report parses as kube-bench JSON", str(exc), weight=2)


def v4(c: Checks) -> None:
    text, err = file_text(f"{COURSE}/04/mismatch.txt")
    c.add(text is not None, "mismatch.txt exists", err or "found", weight=1)
    got = {line.strip() for line in (text or "").splitlines() if line.strip()}
    c.add(got == {"tool-b"}, "mismatch.txt names exactly tool-b", f"lines={sorted(got)}", weight=3)


def v5(c: Checks) -> None:
    sa, err = kjson("serviceaccount", "config-reporter", "cks-rbac")
    c.add(sa is not None, "ServiceAccount config-reporter exists", err or "found", weight=1)
    role, rerr = kjson("role", "config-observer", "cks-rbac")
    c.add(role is not None, "Role config-observer exists", rerr or "found", weight=1)
    binding, berr = kjson("rolebinding", "config-observer-binding", "cks-rbac")
    c.add(binding is not None, "RoleBinding config-observer-binding exists", berr or "found", weight=1)
    user = "system:serviceaccount:cks-rbac:config-reporter"
    c.add(can_i("get", "configmaps", "cks-rbac", user=user), "ServiceAccount can get ConfigMaps", "", weight=1)
    c.add(can_i("list", "configmaps", "cks-rbac", user=user), "ServiceAccount can list ConfigMaps", "", weight=1)
    c.add(not can_i("list", "secrets", "cks-rbac", user=user), "ServiceAccount cannot list Secrets",
          "least privilege", weight=2)
    c.add(not can_i("get", "secrets", "cks-rbac", user=user), "ServiceAccount cannot get Secrets",
          "least privilege", weight=2)


def v6(c: Checks) -> None:
    default, err = kjson("serviceaccount", "default", "cks-accounts")
    c.add(default is not None, "default ServiceAccount exists", err or "found", weight=1)
    if default:
        c.add(default.get("automountServiceAccountToken") is False, "default ServiceAccount disables token automount",
              f"automount={default.get('automountServiceAccountToken')!r}", weight=2)
    runner, rerr = kjson("serviceaccount", "ci-runner", "cks-accounts")
    c.add(runner is not None, "ServiceAccount ci-runner exists", rerr or "found", weight=1)
    if runner:
        c.add(runner.get("automountServiceAccountToken") is False, "ci-runner disables token automount",
              f"automount={runner.get('automountServiceAccountToken')!r}", weight=2)


def v7(c: Checks) -> None:
    c.add(not can_i("get", "secrets", user="system:anonymous"),
          "system:anonymous can no longer get Secrets", "anonymous access must be denied", weight=3)
    bindings, _ = kjson_list("clusterrolebindings")
    dangerous = []
    for binding in bindings:
        subjects = binding.get("subjects", []) or []
        if any(s.get("name") == "system:anonymous" for s in subjects):
            if binding.get("roleRef", {}).get("name") == "cluster-admin":
                dangerous.append(binding.get("metadata", {}).get("name"))
    c.add(not dangerous, "No ClusterRoleBinding grants anonymous cluster-admin", f"found={dangerous}", weight=2)


def v8(c: Checks) -> None:
    pod, err = kjson("pod", "apparmor-test", "cks-hardening")
    c.add(pod is not None, "Pod apparmor-test exists", err or "found", weight=1)
    aa = _sudo("aa-status")
    c.add(aa.returncode == 0 and "meridian-readonly" in aa.stdout, "AppArmor profile meridian-readonly is loaded",
          "loaded" if "meridian-readonly" in (aa.stdout or "") else "missing", weight=2)
    if not pod:
        return
    spec = pod.get("spec", {}) or {}
    cont = container_named(spec, "app") or first_container(spec)
    sctx = (cont or {}).get("securityContext") or {}
    prof = sctx.get("appArmorProfile") or {}
    annotation = ((cont or {}).get("appArmorProfile") if False else None)
    ann_map = (pod.get("metadata", {}).get("annotations") or {}) or {}
    ann_ok = ann_map.get(f"container.apparmor.security.beta.kubernetes.io/{(cont or {}).get('name', 'app')}") == "localhost/meridian-readonly"
    field_ok = prof.get("type", "").lower() == "localhost" and str(prof.get("localhostProfile", "")).replace("localhost/", "") == "meridian-readonly"
    c.add(field_ok or ann_ok, "AppArmor localhost profile is enabled for the container",
          f"profile={prof!r}, annotation={ann_ok}", weight=2)
    c.add(_on_node(spec, WORKER), "Pod is pinned to labs-worker-1", f"nodeSelector={spec.get('nodeSelector')!r}", weight=1)
    c.add(pod.get("status", {}).get("phase") == "Running" and pod_ready(pod), "apparmor-test is Running and Ready",
          f"phase={pod.get('status', {}).get('phase')!r}", weight=2)


def v9(c: Checks) -> None:
    pod, err = kjson("pod", "sealed-pod", "cks-runtime")
    c.add(pod is not None, "Pod sealed-pod exists", err or "found", weight=1)
    if not pod:
        return
    spec = pod.get("spec", {}) or {}
    sctx = spec.get("securityContext") or {}
    c.add(sctx.get("runAsNonRoot") is True, "runAsNonRoot is true", "", weight=1)
    c.add(sctx.get("runAsUser") == 20002, "runAsUser is 20002", f"runAsUser={sctx.get('runAsUser')!r}", weight=1)
    app = container_named(spec, "app") or first_container(spec)
    c.add(bool(app) and app.get("image") == "busybox:1.36" and "sleep" in command_string(app),
          "Container app uses busybox:1.36 and sleeps", f"image={(app or {}).get('image')!r}", weight=1)
    cs = (app or {}).get("securityContext") or {}
    c.add(cs.get("allowPrivilegeEscalation") is False, "allowPrivilegeEscalation is false", "", weight=1)
    c.add(cs.get("readOnlyRootFilesystem") is True, "readOnlyRootFilesystem is true", "", weight=1)
    drops = (cs.get("capabilities") or {}).get("drop") or []
    c.add("ALL" in [str(x).upper() for x in drops], "All capabilities are dropped", f"drop={drops}", weight=1)
    prof = ((cs.get("seccompProfile") or sctx.get("seccompProfile")) or {}).get("type")
    c.add(prof == "RuntimeDefault", "Seccomp profile is RuntimeDefault", f"profile={prof!r}", weight=1)
    c.add(pod.get("status", {}).get("phase") == "Running" and pod_ready(pod), "sealed-pod is Running and Ready", "", weight=2)


def v10(c: Checks) -> None:
    ns, err = kjson("namespace", "cks-psa")
    c.add(ns is not None, "Namespace cks-psa exists", err or "found", weight=1)
    if ns:
        labels = (ns.get("metadata", {}).get("labels") or {})
        c.add(labels.get("pod-security.kubernetes.io/enforce") == "restricted", "PSA enforces restricted profile",
              f"labels={labels.get('pod-security.kubernetes.io/enforce')!r}", weight=2)
    dep, derr = kjson("deployment", "restricted-app", "cks-psa")
    c.add(dep is not None, "Deployment restricted-app exists", derr or "found", weight=1)
    if not dep:
        return
    spec = pod_spec(dep)
    c.add(dep.get("spec", {}).get("replicas") == 1, "Deployment has one replica", "", weight=1)
    c.add((spec.get("securityContext") or {}).get("runAsNonRoot") is True, "Pod securityContext runAsNonRoot is true", "", weight=1)
    c.add(any(((c.get("securityContext") or {}).get("seccompProfile") or {}).get("type") == "RuntimeDefault"
              for c in spec.get("containers", [])) or
          (spec.get("securityContext") or {}).get("seccompProfile", {}).get("type") == "RuntimeDefault",
          "Pod uses RuntimeDefault seccomp", "", weight=1)
    all_drop = True
    no_priv = True
    for cont in spec.get("containers", []):
        cs = cont.get("securityContext") or {}
        no_priv = no_priv and cs.get("allowPrivilegeEscalation") is False
        drops = [str(x).upper() for x in (cs.get("capabilities") or {}).get("drop", []) or []]
        all_drop = all_drop and "ALL" in drops
    c.add(no_priv, "Container forbids privilege escalation", "", weight=1)
    c.add(all_drop, "Container drops ALL capabilities", "", weight=1)
    ok, detail = rollout_ready(dep, 1)
    c.add(ok, "restricted-app Deployment is Ready", detail, weight=2)


def v11(c: Checks) -> None:
    rc, err = kjson("runtimeclass", "gvisor")
    c.add(rc is not None, "RuntimeClass gvisor exists", err or "found", weight=1)
    if rc:
        c.add(rc.get("handler") == "runsc", "RuntimeClass handler is runsc", f"handler={rc.get('handler')!r}", weight=2)
    pod, perr = kjson("pod", "sandboxed-test", "cks-runtime")
    c.add(pod is not None, "Pod sandboxed-test exists", perr or "found", weight=1)
    if not pod:
        return
    spec = pod.get("spec", {}) or {}
    c.add(spec.get("runtimeClassName") == "gvisor", "Pod uses runtimeClassName gvisor",
          f"runtimeClassName={spec.get('runtimeClassName')!r}", weight=2)
    c.add(_on_node(spec, WORKER), "Pod is pinned to labs-worker-1", f"nodeName={spec.get('nodeName')!r}", weight=1)
    cont = first_container(spec)
    c.add(bool(cont) and cont.get("image") == "busybox:1.36", "Pod uses busybox:1.36", "", weight=1)
    c.add(pod.get("status", {}).get("phase") == "Running" and pod_ready(pod), "sandboxed-test is Running and Ready",
          f"phase={pod.get('status', {}).get('phase')!r}", weight=2)


def v12(c: Checks) -> None:
    secret, err = kjson("secret", "merchant-key", "cks-secrets")
    c.add(secret is not None, "Secret merchant-key exists", err or "found", weight=1)
    pod, perr = kjson("pod", "token-client", "cks-secrets")
    c.add(pod is not None, "Pod token-client exists", perr or "found", weight=1)
    if secret:
        c.add(secret.get("immutable") is True, "Secret is immutable", f"immutable={secret.get('immutable')!r}", weight=2)
        try:
            token = Path(f"{COURSE}/12/new-token.txt").read_text().strip()
            got = base64.b64decode((secret.get("data") or {}).get("API_TOKEN", "")).decode().strip()
            c.add(got == token, "API_TOKEN was rotated to the new token", f"length={len(got)}", weight=2)
        except Exception:
            c.add(False, "API_TOKEN was rotated to the new token", "could not decode secret", weight=2)
    if not pod:
        return
    spec = pod.get("spec", {}) or {}
    env_ok = False
    for cont in spec.get("containers", []) or []:
        for env in cont.get("env", []) or []:
            ref = (env.get("valueFrom") or {}).get("secretKeyRef") or {}
            if env.get("name") == "API_TOKEN" and ref.get("name") == "merchant-key" and ref.get("key") == "API_TOKEN":
                env_ok = True
        for ef in cont.get("envFrom", []) or []:
            if (ef.get("secretRef") or {}).get("name") == "merchant-key":
                env_ok = True
    c.add(env_ok, "API_TOKEN is exposed to token-client from the Secret", "", weight=2)
    c.add(pod.get("status", {}).get("phase") == "Running" and pod_ready(pod), "token-client is Running and Ready", "", weight=1)


def v13(c: Checks) -> None:
    text, err = file_text(f"{COURSE}/13/trivy.json")
    c.add(text is not None and bool(text.strip()), "Trivy report exists", err or "found", weight=1)
    if not text:
        return
    try:
        data = json.loads(text)
        c.add("ArtifactName" in data and "1.27-alpine" in str(data.get("ArtifactName")),
              "Report is for nginx:1.27-alpine", f"artifact={data.get('ArtifactName')!r}", weight=1)
        results = data.get("Results")
        c.add(isinstance(results, list) and len(results) > 0, "Report contains vulnerability Results",
              f"results={len(results) if isinstance(results, list) else None}", weight=2)
        c.add("SchemaVersion" in data, "Report is Trivy JSON with a SchemaVersion", "", weight=1)
        c.add(any("Vulnerabilities" in str(r) for r in (results or [])), "At least one result includes Vulnerabilities", "", weight=1)
    except Exception as exc:
        c.add(False, "Report is valid JSON", str(exc), weight=2)


def v14(c: Checks) -> None:
    file_ok, err = file_text(f"{COURSE}/14/safe-pod.yaml")
    c.add(file_ok is not None, "safe-pod.yaml exists", err or "found", weight=1)
    pod, perr = kjson("pod", "safe-app", "cks-hardening")
    c.add(pod is not None, "Pod safe-app exists", perr or "found", weight=1)
    if not pod:
        return
    spec = pod.get("spec", {}) or {}
    cont = first_container(spec)
    c.add(bool(cont) and cont.get("image") == "busybox:1.36", "Pod uses busybox:1.36",
          f"image={(cont or {}).get('image')!r}", weight=1)
    c.add((spec.get("securityContext") or {}).get("runAsNonRoot") is True, "runAsNonRoot is true", "", weight=1)
    c.add((spec.get("securityContext") or {}).get("runAsUser") == 20004, "runAsUser is 20004", "", weight=1)
    cs = (cont or {}).get("securityContext") or {}
    c.add(cs.get("allowPrivilegeEscalation") is False, "allowPrivilegeEscalation is false", "", weight=1)
    c.add(cs.get("readOnlyRootFilesystem") is True, "readOnlyRootFilesystem is true", "", weight=1)
    c.add("ALL" in [str(x).upper() for x in (cs.get("capabilities") or {}).get("drop", []) or []],
          "All capabilities are dropped", "", weight=1)
    prof = ((cs.get("seccompProfile") or spec.get("securityContext", {}).get("seccompProfile") or {}) or {}).get("type")
    c.add(prof == "RuntimeDefault", "Seccomp profile is RuntimeDefault", "", weight=1)
    c.add(pod.get("status", {}).get("phase") == "Running" and pod_ready(pod), "safe-app is Running and Ready", "", weight=2)


def v15(c: Checks) -> None:
    text, err = file_text(f"{COURSE}/15/actor.txt")
    c.add(text is not None, "actor.txt exists", err or "found", weight=1)
    c.add(text is not None and text.strip() == "marisol.reyes@meridian.example",
          "Actor is the successful Secret reader", ("value=" + (text or "").strip()[:100]) if text else "missing", weight=3)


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
    rule = next((r for r in rules if isinstance(r, dict) and r.get("rule") == "Write Shadow File"), None)
    c.add(rule is not None, "Rule 'Write Shadow File' exists", f"rules={len(rules)}", weight=2)
    if not rule:
        return
    c.add(rule.get("priority") == "CRITICAL", "Rule priority is CRITICAL", f"priority={rule.get('priority')!r}", weight=1)
    cond = str(rule.get("condition", ""))
    c.add("/etc/shadow" in cond and "write" in cond.lower() and "evt" in cond.lower(),
          "Condition detects writes to /etc/shadow", f"condition={cond[:160]!r}", weight=2)
    tags = rule.get("tags") or []
    c.add({"filesystem", "mitre_credential_access"} <= set(tags), "Tags include filesystem and mitre_credential_access",
          f"tags={tags}", weight=1)
    out = str(rule.get("output", ""))
    c.add(("%fd.name" in out or "file=" in out) and ("user" in out.lower() or "%user.name" in out),
          "Output mentions the file and user", f"output={out[:120]!r}", weight=1)


def v17(c: Checks) -> None:
    policy, err = kjson("validatingadmissionpolicy", "no-privileged")
    c.add(policy is not None, "ValidatingAdmissionPolicy no-privileged exists", err or "found", weight=1)
    binding, berr = kjson("validatingadmissionpolicybinding", "no-privileged-binding")
    c.add(binding is not None, "ValidatingAdmissionPolicyBinding no-privileged-binding exists", berr or "found", weight=1)
    if policy:
        spec = policy.get("spec", {}) or {}
        rules = ((spec.get("matchConstraints") or {}).get("resourceRules") or [])
        c.add(any("pods" in (r.get("resources") or []) and "CREATE" in [str(x).upper() for x in (r.get("operations") or [])]
                  for r in rules), "Policy matches v1 Pod CREATE/UPDATE", "", weight=1)
        text = json.dumps(spec.get("validations", []))
        c.add("privileged" in text, "Validation expression mentions privileged containers", "", weight=1)
    if binding:
        bspec = binding.get("spec", {}) or {}
        c.add(bspec.get("policyName") == "no-privileged", "Binding references no-privileged", "", weight=1)
        c.add("Deny" in (bspec.get("validationActions") or []), "Validation action includes Deny", "", weight=1)
        c.add(((bspec.get("matchResources") or {}).get("namespaceSelector") or {}).get("matchLabels", {}).get("admission") == "enforce",
              "Binding matches admission=enforce namespaces", "", weight=1)
    # Server-side admission probes: normal pod allowed, privileged pod denied.
    normal = '''apiVersion: v1
kind: Pod
metadata:
  name: admission-ok-probe
  namespace: cks-admission
spec:
  containers:
  - name: ok
    image: busybox:1.36
    command: ["sh", "-c", "sleep 1"]
'''
    bad = normal.replace("admission-ok-probe", "admission-bad-probe") + '''    securityContext:
      privileged: true
'''
    p_ok = kube("apply", "--dry-run=server", "-f", "-", stdin=normal, timeout=30)
    c.add(p_ok.returncode == 0, "A normal Pod is admitted by the policy",
          (p_ok.stdout + p_ok.stderr)[-160:], weight=2)
    p_bad = kube("apply", "--dry-run=server", "-f", "-", stdin=bad, timeout=30)
    out = p_bad.stdout + p_bad.stderr
    c.add(p_bad.returncode != 0 and ("privileged" in out.lower() or "denied" in out.lower() or "admission" in out.lower()),
          "A privileged Pod is rejected by the policy", out[-200:], weight=3)


VALIDATORS = {i: globals()[f"v{i}"] for i in range(1, 18)}


def main() -> int:
    if len(sys.argv) != 2 or not sys.argv[1].isdigit() or int(sys.argv[1]) not in VALIDATORS:
        print(json.dumps({"passed": False, "checks": [{"ok": False, "name": "Usage",
              "detail": "cks_validators.py <1-17>"}], "summary": "Invalid scenario id"}))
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
