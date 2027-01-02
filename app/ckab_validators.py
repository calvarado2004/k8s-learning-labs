#!/usr/bin/env python3
"""Validators for the 17 CKA B exercises in K8s Learning Labs."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import traceback

from validators import (
    Checks, kube, kjson, kjson_list, file_text, same_quantity, container_named,
    pod_spec, first_container, rollout_ready, can_i, command_string,
    http_get, _probe_until, _exec_http_ok, parse_quantity, pod_ready,
    deployment_pods,
)


def helm(*args: str, timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run(["helm", *args], text=True, capture_output=True, timeout=timeout)


def _int(value: object):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _sudo_text(path: str) -> str:
    try:
        p = subprocess.run(["sudo", "-n", "cat", path], text=True,
                           capture_output=True, timeout=15)
        return p.stdout if p.returncode == 0 else ""
    except Exception:
        return ""


def _addresses(ep: dict | None) -> int:
    return sum(len(s.get("addresses", []) or []) for s in (ep or {}).get("subsets", []) or [])


def v1(c: Checks) -> None:
    pv, err = kjson("persistentvolume", "job-archive")
    c.add(pv is not None, "PersistentVolume job-archive exists", err or "found", weight=1)
    if pv:
        spec = pv.get("spec", {}) or {}
        c.add(same_quantity((spec.get("capacity") or {}).get("storage"), "2Gi"),
              "job-archive capacity is 2Gi", f"capacity={spec.get('capacity')!r}", weight=1)
        c.add("ReadWriteOnce" in (spec.get("accessModes") or []), "job-archive is ReadWriteOnce",
              f"accessModes={spec.get('accessModes')!r}", weight=1)
        c.add(spec.get("persistentVolumeReclaimPolicy") == "Retain",
              "job-archive reclaim policy is Retain", f"policy={spec.get('persistentVolumeReclaimPolicy')!r}", weight=1)
        c.add(spec.get("storageClassName") == "archive", "job-archive storageClassName is archive",
              f"class={spec.get('storageClassName')!r}", weight=1)
        c.add((spec.get("local") or {}).get("path") == "/srv/ckab-archive",
              "job-archive is local at /srv/ckab-archive", f"local={spec.get('local')!r}", weight=1)
        affinity_ok = False
        terms = ((spec.get("nodeAffinity") or {}).get("required") or {}).get("nodeSelectorTerms", []) or []
        for term in terms:
            for expr in term.get("matchExpressions", []) or []:
                if (expr.get("key") == "kubernetes.io/hostname"
                        and expr.get("operator") == "In"
                        and "labs-worker-1" in (expr.get("values") or [])):
                    affinity_ok = True
        c.add(affinity_ok, "job-archive nodeAffinity allows only labs-worker-1",
              f"nodeAffinity={spec.get('nodeAffinity')!r}", weight=2)
    pvc, perr = kjson("persistentvolumeclaim", "job-archive-claim", "ckab-storage")
    c.add(pvc is not None, "PVC job-archive-claim exists in ckab-storage", perr or "found", weight=1)
    if pvc:
        c.add(pvc.get("status", {}).get("phase") == "Bound", "job-archive-claim is Bound",
              f"phase={pvc.get('status', {}).get('phase')}", weight=1)
        c.add(pvc.get("spec", {}).get("storageClassName") == "archive",
              "job-archive-claim uses storage class archive", weight=1)
    pod, derr = kjson("pod", "archive-writer", "ckab-storage")
    c.add(pod is not None, "Pod archive-writer exists in ckab-storage", derr or "found", weight=1)
    if pod:
        c.add(pod.get("spec", {}).get("nodeName") == "labs-worker-1",
              "archive-writer runs on labs-worker-1", f"nodeName={pod.get('spec', {}).get('nodeName')!r}", weight=2)
        c.add(pod_ready(pod), "archive-writer Pod is Ready", weight=1)
        names = [v.get("persistentVolumeClaim", {}).get("claimName")
                 for v in (pod.get("spec", {}).get("volumes") or [])]
        c.add("job-archive-claim" in names, "archive-writer mounts job-archive-claim",
              f"volumes={names!r}", weight=1)


def v2(c: Checks) -> None:
    pvc, err = kjson("persistentvolumeclaim", "legacy-claim", "ckab-storage")
    c.add(pvc is not None, "PVC legacy-claim exists in ckab-storage", err or "found", weight=1)
    if pvc:
        c.add(pvc.get("status", {}).get("phase") == "Bound", "legacy-claim is Bound",
              f"phase={pvc.get('status', {}).get('phase')}", weight=2)
        c.add(pvc.get("spec", {}).get("storageClassName") == "legacy",
              "legacy-claim uses storage class legacy", f"class={pvc.get('spec', {}).get('storageClassName')!r}", weight=1)
        c.add(pvc.get("spec", {}).get("volumeName") == "legacy-store",
              "legacy-claim is bound to legacy-store", f"volumeName={pvc.get('spec', {}).get('volumeName')!r}", weight=1)
    dep, derr = kjson("deployment", "legacy-app", "ckab-storage")
    c.add(dep is not None, "Deployment legacy-app exists", derr or "found", weight=1)
    if dep:
        ok, detail = rollout_ready(dep, 1)
        c.add(ok, "legacy-app Deployment is Ready", detail, weight=2)


def v3(c: Checks) -> None:
    sa, err = kjson("serviceaccount", "dashboard-reader", "ckab-arch")
    c.add(sa is not None, "ServiceAccount dashboard-reader exists", err or "found", weight=1)
    rb, berr = kjson("rolebinding", "dashboard-reader-view", "ckab-arch")
    c.add(rb is not None, "RoleBinding dashboard-reader-view exists in ckab-arch", berr or "found", weight=1)
    if rb:
        ref = rb.get("roleRef", {}) or {}
        c.add(ref.get("kind") == "ClusterRole" and ref.get("name") == "view",
              "RoleBinding references ClusterRole view", f"roleRef={ref!r}", weight=1)
        subs = rb.get("subjects", []) or []
        c.add(any(s.get("kind") == "ServiceAccount" and s.get("name") == "dashboard-reader"
                  and s.get("namespace") == "ckab-arch" for s in subs),
              "RoleBinding subject is dashboard-reader", f"subjects={subs!r}", weight=1)
    user = "system:serviceaccount:ckab-arch:dashboard-reader"
    c.add(can_i("list", "pods", "ckab-arch", user=user),
          "dashboard-reader can list Pods in ckab-arch", weight=2)
    c.add(not can_i("list", "pods", "kube-system", user=user),
          "dashboard-reader cannot list Pods in kube-system", weight=2)


def v4(c: Checks) -> None:
    csr, err = kjson("certificatesigningrequest", "metrics-auditor-csr")
    c.add(csr is not None, "CSR metrics-auditor-csr exists", err or "found", weight=1)
    if csr:
        c.add(bool((csr.get("status", {}) or {}).get("certificate")),
              "CSR metrics-auditor-csr has a certificate", weight=2)
        conds = (csr.get("status", {}) or {}).get("conditions", []) or []
        c.add(any(x.get("type") == "Approved" and x.get("status") == "True" for x in conds),
              "CSR metrics-auditor-csr is Approved", weight=1)
        signer = (csr.get("spec", {}) or {}).get("signerName")
        c.add(signer == "kubernetes.io/kube-apiserver-client",
              "CSR uses signerName kubernetes.io/kube-apiserver-client", f"signer={signer!r}", weight=1)
    path = "/course/ckab/04/metrics-auditor.kubeconfig"
    text, terr = file_text(path)
    c.add(text is not None and "client-certificate-data" in text,
          "metrics-auditor kubeconfig exists at /course/ckab/04", terr or "found", weight=1)
    rb, berr = kjson("rolebinding", "metrics-auditor-view", "ckab-arch")
    c.add(rb is not None, "RoleBinding metrics-auditor-view exists", berr or "found", weight=1)
    if rb:
        ref = rb.get("roleRef", {}) or {}
        c.add(ref.get("kind") == "ClusterRole" and ref.get("name") == "view",
              "metrics-auditor-view references ClusterRole view", weight=1)
        subs = rb.get("subjects", []) or []
        c.add(any(s.get("kind") == "User" and s.get("name") == "metrics-auditor" for s in subs),
              "metrics-auditor-view grants User metrics-auditor", weight=1)
    if text is not None:
        can = kube("--kubeconfig", path, "auth", "can-i", "list", "pods", "-n", "ckab-arch")
        c.add(can.returncode == 0 and (can.stdout or "").strip().lower().startswith("yes"),
              "metrics-auditor can list Pods in ckab-arch", (can.stdout or can.stderr)[:160], weight=2)
        deny = kube("--kubeconfig", path, "auth", "can-i", "list", "secrets", "-n", "ckab-arch")
        c.add((deny.stdout or "").strip().lower().startswith("no"),
              "metrics-auditor cannot list Secrets in ckab-arch", (deny.stdout or deny.stderr)[:160], weight=2)


def v5(c: Checks) -> None:
    text, err = file_text("/course/ckab/05/join-command.txt")
    c.add(text is not None, "join-command.txt exists", err or "found", weight=1)
    if not text:
        return
    c.add("kubeadm join" in text and "--token" in text,
          "join command looks like a kubeadm join command", text.strip()[:160], weight=1)
    c.add("--discovery-token-ca-cert-hash" in text and "sha256:" in text,
          "join command includes the CA cert hash", weight=1)
    match = re.search(r"--token\s+([a-z0-9]{6})\.([a-z0-9]{16})", text)
    c.add(match is not None, "join command contains a bootstrap token", weight=1)
    if match:
        secret, serr = kjson("secret", f"bootstrap-token-{match.group(1)}", "kube-system")
        c.add(secret is not None, "bootstrap-token Secret exists for the token",
              serr or f"bootstrap-token-{match.group(1)}", weight=2)


def v6(c: Checks) -> None:
    text = _sudo_text("/var/lib/kubelet/config.yaml")
    c.add(bool(text), "Read /var/lib/kubelet/config.yaml", weight=1)
    c.add(re.search(r"(?m)^\s*rotateCertificates:\s*true\s*$", text) is not None,
          "rotateCertificates is true in kubelet config", weight=3)
    node, err = kjson("node", "labs-control")
    ready = bool(node) and any(x.get("type") == "Ready" and x.get("status") == "True"
                               for x in (node.get("status", {}) or {}).get("conditions", []) or [])
    c.add(ready, "labs-control node is Ready", err or "found", weight=2)


def v7(c: Checks) -> None:
    st = helm("status", "clock", "-n", "ckab-helm")
    c.add(st.returncode == 0, "Helm release clock exists in ckab-helm",
          (st.stderr or st.stdout).strip().splitlines()[-1][:160] if (st.stderr or st.stdout) else "", weight=2)
    dep, err = kjson("deployment", "clock", "ckab-helm")
    c.add(dep is not None, "Deployment clock exists in ckab-helm", err or "found", weight=1)
    if dep:
        cont = first_container(pod_spec(dep))
        c.add((cont or {}).get("image") == "nginx:1.31-alpine", "clock uses nginx:1.31-alpine",
              f"image={(cont or {}).get('image')!r}", weight=2)
        c.add(_int(dep.get("spec", {}).get("replicas")) == 2, "clock has two replicas", weight=1)
        ok, detail = rollout_ready(dep, 2)
        c.add(ok, "clock Deployment is Ready", detail, weight=2)
    svc, serr = kjson("service", "clock", "ckab-helm")
    c.add(svc is not None, "Service clock exists in ckab-helm", serr or "found", weight=1)


def v8(c: Checks) -> None:
    dep, err = kjson("deployment", "ledger-api", "ckab-trouble")
    c.add(dep is not None, "Deployment ledger-api exists in ckab-trouble", err or "found", weight=1)
    if not dep:
        return
    api = container_named(pod_spec(dep), "api")
    env = (api or {}).get("env", []) or []
    ok_env = False
    for e in env:
        ref = ((e.get("valueFrom") or {}).get("configMapKeyRef") or {})
        if e.get("name") == "DSN" and ref.get("name") == "ledger-config" and ref.get("key") == "LEDGER_DSN":
            ok_env = True
    c.add(ok_env, "DSN reads ledger-config key LEDGER_DSN", f"env={env!r}", weight=2)
    ok, detail = rollout_ready(dep, 1)
    c.add(ok, "ledger-api Deployment is Ready", detail, weight=2)


def v9(c: Checks) -> None:
    svc, err = kjson("service", "inventory", "ckab-trouble")
    c.add(svc is not None, "Service inventory exists", err or "found", weight=1)
    ep, eerr = kjson("endpoints", "inventory", "ckab-trouble")
    c.add(_addresses(ep) > 0, "Service inventory has Endpoints", f"addresses={_addresses(ep)} {eerr}", weight=2)
    dep, derr = kjson("deployment", "inventory", "ckab-trouble")
    c.add(dep is not None, "Deployment inventory exists", derr or "found", weight=1)
    if dep:
        ok, detail = rollout_ready(dep, 1)
        c.add(ok, "inventory Deployment is Ready", detail, weight=1)
    reachable, rdetail = _probe_until(
        lambda: _exec_http_ok("ckab-trouble", "client", "http://inventory.ckab-trouble.svc.cluster.local/"),
        attempts=8, delay=1.0)
    c.add(reachable, "client can reach inventory Service", rdetail, weight=2)


def v10(c: Checks) -> None:
    dep, err = kjson("deployment", "report-jobs", "ckab-trouble")
    c.add(dep is not None, "Deployment report-jobs exists", err or "found", weight=1)
    if not dep:
        return
    worker = container_named(pod_spec(dep), "worker")
    req = (((worker or {}).get("resources") or {}).get("requests") or {}).get("cpu")
    try:
        ok = parse_quantity(req) <= 0.5
    except Exception:
        ok = False
    c.add(ok, "CPU request is at or below 500m", f"requests.cpu={req!r}", weight=2)
    okr, detail = rollout_ready(dep, 1)
    c.add(okr, "report-jobs Deployment is Ready", detail, weight=2)
    pods = deployment_pods(dep, "ckab-trouble")
    c.add(bool(pods) and all(p.get("spec", {}).get("nodeName") for p in pods),
          "report-jobs Pods are scheduled", f"pods={len(pods)}", weight=1)


def v11(c: Checks) -> None:
    cm, err = kjson("configmap", "docs-site-config", "ckab-trouble")
    c.add(cm is not None, "ConfigMap docs-site-config exists in ckab-trouble", err or "found", weight=1)
    if cm:
        value = (cm.get("data") or {}).get("index.html", "")
        c.add("Docs site" in value, "ConfigMap index.html holds the docs page", f"len={len(value)}", weight=1)
    dep, derr = kjson("deployment", "docs-site", "ckab-trouble")
    c.add(dep is not None, "Deployment docs-site exists", derr or "found", weight=1)
    if dep:
        ok, detail = rollout_ready(dep, 1)
        c.add(ok, "docs-site Deployment is Ready", detail, weight=2)


def v13(c: Checks) -> None:
    node, err = kjson("node", "labs-worker-2")
    c.add(node is not None, "Node labs-worker-2 exists", err or "found", weight=1)
    tainted = False
    if node:
        for t in (node.get("spec", {}) or {}).get("taints", []) or []:
            if (t.get("key") == "dedicated" and t.get("value") == "ingest"
                    and t.get("effect") == "NoSchedule"):
                tainted = True
    c.add(tainted, "labs-worker-2 has taint dedicated=ingest:NoSchedule", weight=2)
    dep, derr = kjson("deployment", "ingest", "ckab-sched")
    c.add(dep is not None, "Deployment ingest exists in ckab-sched", derr or "found", weight=1)
    if dep:
        spec = pod_spec(dep)
        tol_ok = any(t.get("key") == "dedicated" and t.get("value") == "ingest"
                     and (t.get("effect") or "NoSchedule") == "NoSchedule"
                     for t in (spec.get("tolerations") or []))
        c.add(tol_ok, "ingest tolerates dedicated=ingest:NoSchedule", f"tolerations={spec.get('tolerations')!r}", weight=2)
        c.add((spec.get("nodeSelector") or {}).get("kubernetes.io/hostname") == "labs-worker-2",
              "ingest is pinned to labs-worker-2", f"nodeSelector={spec.get('nodeSelector')!r}", weight=1)
        ok, detail = rollout_ready(dep, 1)
        c.add(ok, "ingest Deployment is Ready", detail, weight=2)
        pods = [p for p in deployment_pods(dep, "ckab-sched")
                if not (p.get("metadata", {}) or {}).get("deletionTimestamp")]
        c.add(bool(pods) and all(p.get("spec", {}).get("nodeName") == "labs-worker-2" for p in pods),
              "ingest Pods run on labs-worker-2", f"nodes={[p.get('spec', {}).get('nodeName') for p in pods]}", weight=1)


def v12(c: Checks) -> None:
    dep, err = kjson("deployment", "spread-api", "ckab-sched")
    c.add(dep is not None, "Deployment spread-api exists", err or "found", weight=1)
    if not dep:
        return
    c.add(_int(dep.get("spec", {}).get("replicas")) == 2, "spread-api has two replicas", weight=1)
    aff = (pod_spec(dep).get("affinity") or {}).get("podAntiAffinity") or {}
    terms = aff.get("requiredDuringSchedulingIgnoredDuringExecution") or []
    ok_term = False
    for term in terms:
        if term.get("topologyKey") != "kubernetes.io/hostname":
            continue
        sel = (term.get("labelSelector") or {}).get("matchLabels") or {}
        if sel.get("app") == "spread-api":
            ok_term = True
    c.add(ok_term, "required podAntiAffinity on hostname for app=spread-api", weight=2)
    ok, detail = rollout_ready(dep, 2)
    c.add(ok, "spread-api Deployment is Ready", detail, weight=1)
    pods = deployment_pods(dep, "ckab-sched")
    nodes = {p.get("spec", {}).get("nodeName") for p in pods}
    c.add(len(pods) == 2 and len(nodes) == 2, "two spread-api Pods run on different nodes",
          f"nodes={sorted(x for x in nodes if x)}", weight=2)


def v14(c: Checks) -> None:
    pc, err = kjson("priorityclass", "critical-batch")
    c.add(pc is not None, "PriorityClass critical-batch exists", err or "found", weight=1)
    if pc:
        c.add(_int(pc.get("value")) == 100000, "critical-batch has value 100000",
              f"value={pc.get('value')!r}", weight=1)
        c.add(pc.get("preemptionPolicy") == "Never", "preemptionPolicy is Never",
              f"preemptionPolicy={pc.get('preemptionPolicy')!r}", weight=1)
        c.add(not pc.get("globalDefault", False), "globalDefault is false", weight=1)
    dep, derr = kjson("deployment", "batch-critical", "ckab-sched")
    c.add(dep is not None, "Deployment batch-critical exists", derr or "found", weight=1)
    if dep:
        c.add(pod_spec(dep).get("priorityClassName") == "critical-batch",
              "batch-critical uses priorityClassName critical-batch", weight=1)
        ok, detail = rollout_ready(dep, 1)
        c.add(ok, "batch-critical Deployment is Ready", detail, weight=1)
        pods = deployment_pods(dep, "ckab-sched")
        c.add(bool(pods) and _int((pods[0].get("spec", {}) or {}).get("priority")) == 100000,
              "batch-critical Pod has priority 100000",
              f"priority={(pods[0].get('spec', {}) if pods else {}).get('priority')!r}", weight=2)


def v15(c: Checks) -> None:
    cm, err = kjson("configmap", "coredns", "kube-system")
    c.add(cm is not None, "ConfigMap coredns exists", err or "found", weight=1)
    core = ((cm or {}).get("data") or {}).get("Corefile", "")
    c.add("legacy.internal" in core and "10.20.30.40" in core,
          "Corefile hosts block maps legacy.internal to 10.20.30.40", weight=2)
    c.add("registry.labs.local" in core, "existing registry.labs.local host entry is kept", weight=1)

    def probe():
        p = kube("-n", "ckab-trouble", "exec", "deployment/client", "--",
                 "nslookup", "legacy.internal", timeout=25)
        out = (p.stdout or "") + "\n" + (p.stderr or "")
        return p.returncode == 0 and "10.20.30.40" in out, out.strip()[-160:]

    ok, detail = _probe_until(probe, attempts=25, delay=2.0)
    c.add(ok, "Pod lookup resolves legacy.internal to 10.20.30.40", detail, weight=2)


def v16(c: Checks) -> None:
    svc, err = kjson("service", "edge-web", "ckab-net")
    c.add(svc is not None, "Service edge-web exists in ckab-net", err or "found", weight=1)
    if svc:
        spec = svc.get("spec", {}) or {}
        c.add(spec.get("type") == "NodePort", "edge-web is a NodePort Service", f"type={spec.get('type')!r}", weight=1)
        ports = spec.get("ports", []) or []
        ok_port = any(_int(p.get("nodePort")) == 30123 and _int(p.get("port")) == 80 for p in ports)
        c.add(ok_port, "edge-web exposes port 80 on nodePort 30123", f"ports={ports!r}", weight=2)
        sel = spec.get("selector", {}) or {}
        c.add(sel.get("app") == "edge-web", "edge-web selects the edge-web Pods", f"selector={sel!r}", weight=1)
    ok, body = _probe_until(
        lambda: (lambda st, b: (st == 200, (b or "")[:120]))(*http_get("http://127.0.0.1:30123/", timeout=4)),
        attempts=20, delay=1.0)
    c.add(ok, "http://127.0.0.1:30123/ returns HTTP 200", body, weight=2)


def v17(c: Checks) -> None:
    policies, perr = kjson_list("networkpolicy", ns="ckab-net")
    policy = next((p for p in policies if (p.get("metadata", {}) or {}).get("name") == "api-from-allowed"), None)
    c.add(policy is not None, "NetworkPolicy api-from-allowed exists in ckab-net", perr or "found", weight=1)
    if policy:
        spec = policy.get("spec", {}) or {}
        sel = (spec.get("podSelector", {}) or {}).get("matchLabels", {}) or {}
        c.add(sel.get("app") == "api", "Policy selects app=api", f"selector={sel!r}", weight=1)
        c.add("Ingress" in (spec.get("policyTypes") or []), "Policy covers Ingress",
              f"policyTypes={spec.get('policyTypes')!r}", weight=1)
        allowed = False
        for rule in spec.get("ingress", []) or []:
            for peer in rule.get("from", []) or []:
                if (peer.get("namespaceSelector") or {}).get("matchLabels", {}).get("access") == "allowed":
                    for port in rule.get("ports", []) or []:
                        if str(port.get("port")) == "80" and str(port.get("protocol", "TCP")).upper() == "TCP":
                            allowed = True
        c.add(allowed, "Ingress allowed from namespaces labelled access=allowed on TCP 80", weight=2)
    allow, adetail = _probe_until(
        lambda: _exec_http_ok("ckab-client", "allowed-client", "http://api.ckab-net.svc.cluster.local/"),
        attempts=8, delay=1.0)
    c.add(allow, "allowed-client in ckab-client can reach api", adetail, weight=2)
    denied, ddetail = _probe_until(
        lambda: (lambda ok, text: (not ok, text))(
            *_exec_http_ok("ckab-net", "blocked-client", "http://api.ckab-net.svc.cluster.local/")),
        attempts=5, delay=1.0)
    c.add(denied, "blocked-client in ckab-net cannot reach api", ddetail, weight=2)


VALIDATORS = {i: globals()[f"v{i}"] for i in range(1, 18)}


def main() -> int:
    if len(sys.argv) != 2 or not sys.argv[1].isdigit() or int(sys.argv[1]) not in VALIDATORS:
        print(json.dumps({"passed": False, "checks": [{"ok": False, "name": "Usage",
              "detail": "ckab_validators.py <1-17>"}], "summary": "Invalid scenario id"}))
        return 2
    number = int(sys.argv[1])
    checks = Checks()
    try:
        VALIDATORS[number](checks)
        result = checks.result()
    except Exception as exc:
        result = {"passed": False, "checks": [{"ok": False, "name": "Validator error",
                  "detail": f"{type(exc).__name__}: {exc}"}], "summary": "The validator could not complete",
                  "trace": traceback.format_exc(limit=3), "pointsEarned": 0, "maxPoints": 1}
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
