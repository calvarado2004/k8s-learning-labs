#!/usr/bin/env python3
"""Validators for the 17 original CKA exercises in K8s Learning Labs."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

from validators import (
    Checks, kube, kjson, kjson_list, file_text, load_yaml_all, http_get,
    same_quantity, container_named, pod_spec, first_container, rollout_ready,
    selector_matches, can_i, command_string, parse_quantity, pod_ready,
)


def helm(*args: str, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(["helm", *args], text=True, capture_output=True, timeout=timeout)


def _endpoint_addresses(namespace: str, name: str) -> int:
    obj, _ = kjson("endpoints", name, namespace)
    if not obj:
        return 0
    return sum(len(s.get("addresses", []) or []) for s in obj.get("subsets", []) or [])


def _probe_until(check, attempts: int = 8, delay: float = 1.0) -> tuple[bool, str]:
    last = ""
    for i in range(attempts):
        ok, last = check()
        if ok:
            return True, last
        if i + 1 < attempts:
            time.sleep(delay)
    return False, last


def _metric_cpu_utilization(hpa: dict) -> int | None:
    for metric in hpa.get("spec", {}).get("metrics", []) or []:
        res = metric.get("resource") or {}
        if metric.get("type") == "Resource" and res.get("name") == "cpu":
            target = res.get("target") or {}
            if target.get("type") == "Utilization" and target.get("averageUtilization") is not None:
                return int(target["averageUtilization"])
    return None


# --------------------------------------------------------------------------- CKA validators
def v1(c: Checks) -> None:
    role, err = kjson("role", "pod-inventory", "cka-access")
    c.add(role is not None, "Role pod-inventory exists in cka-access", err or "found", weight=1)
    if role:
        verbs = set()
        resources = set()
        for rule in role.get("rules", []) or []:
            verbs.update(rule.get("verbs", []) or [])
            resources.update(rule.get("resources", []) or [])
        c.add({"get", "list", "watch"} <= verbs and "pods" in resources,
              "Role grants get/list/watch on Pods", f"verbs={sorted(verbs)}, resources={sorted(resources)}", weight=2)
    binding, berr = kjson("rolebinding", "inventory-bot-binding", "cka-access")
    c.add(binding is not None, "RoleBinding inventory-bot-binding exists", berr or "found", weight=1)
    sa = "system:serviceaccount:cka-access:inventory-bot"
    c.add(can_i("list", "pods", "cka-access", user=sa), "ServiceAccount can list Pods in cka-access",
          "kubectl auth can-i list pods", weight=1)
    c.add(can_i("watch", "pods", "cka-access", user=sa), "ServiceAccount can watch Pods in cka-access",
          "", weight=1)
    c.add(not can_i("delete", "pods", "cka-access", user=sa), "ServiceAccount cannot delete Pods",
          "least privilege check", weight=2)


def v2(c: Checks) -> None:
    role, err = kjson("clusterrole", "node-inventory")
    c.add(role is not None, "ClusterRole node-inventory exists", err or "found", weight=1)
    if role:
        rules = role.get("rules", []) or []
        allowed = any("nodes" in (r.get("resources") or []) and
                      {"get", "list", "watch"} <= set(r.get("verbs") or [])
                      for r in rules)
        c.add(allowed, "ClusterRole grants get/list/watch on nodes", f"rules={len(rules)}", weight=2)
    binding, berr = kjson("clusterrolebinding", "platform-node-viewers")
    c.add(binding is not None, "ClusterRoleBinding platform-node-viewers exists", berr or "found", weight=1)
    c.add(can_i("list", "nodes", user="platform-user", group="platform:viewers"),
          "Group platform:viewers can list Nodes", "", weight=1)
    c.add(not can_i("delete", "nodes", user="platform-user", group="platform:viewers"),
          "Group platform:viewers cannot delete Nodes", "least privilege", weight=2)


def v3(c: Checks) -> None:
    path = "/course/cka/03/etcd-backup.db"
    p = Path(path)
    c.add(p.exists() and p.stat().st_size > 100_000, "etcd snapshot file exists and is non-trivial",
          f"{path} ({p.stat().st_size if p.exists() else 0} bytes)", weight=1)
    if not p.exists():
        return
    env = {**os.environ, "ETCDCTL_API": "3"}
    proc = subprocess.run(["sudo", "-n", "etcdctl", "snapshot", "status", path, "--write-out=json"],
                          text=True, capture_output=True, timeout=30, env=env)
    c.add(proc.returncode == 0, "etcdctl snapshot status accepts the file",
          (proc.stdout or proc.stderr).strip()[-160:], weight=2)
    c.add("revision" in (proc.stdout or "").lower() or "revision" in (proc.stderr or "").lower(),
          "Snapshot status reports a revision", "", weight=1)


def v4(c: Checks) -> None:
    p = helm("list", "-n", "cka-helm", "-o", "json")
    try:
        releases = json.loads(p.stdout or "[]") if p.returncode == 0 else []
    except json.JSONDecodeError:
        releases = []
    rel = next((r for r in releases if r.get("name") == "audit-board"), None)
    c.add(rel is not None, "Helm release audit-board exists in cka-helm", (p.stderr or "").strip()[:120] or "found", weight=2)
    c.add(rel is not None and rel.get("status") == "deployed", "Helm release is deployed",
          f"status={(rel or {}).get('status')!r}", weight=1)
    vp = helm("get", "values", "audit-board", "-n", "cka-helm", "-o", "json")
    try:
        vals = json.loads(vp.stdout or "{}") or {}
    except json.JSONDecodeError:
        vals = {}
    c.add(str(vals.get("replicaCount")) == "3", "Helm value replicaCount is 3", f"replicaCount={vals.get('replicaCount')!r}", weight=1)
    c.add(str((vals.get("image") or {}).get("tag", "")) == "1.27", "Helm image tag is 1.27", f"image={vals.get('image')!r}", weight=2)
    dep, derr = kjson("deployment", "audit-board", "cka-helm")
    c.add(dep is not None, "Deployment audit-board exists", derr or "found", weight=1)
    if dep:
        web = first_container(pod_spec(dep))
        c.add(bool(web) and str(web.get("image", "")).endswith(":1.27"), "Deployment image tag is 1.27",
              f"image={(web or {}).get('image')!r}", weight=1)
        c.add(dep.get("spec", {}).get("replicas") == 3, "Deployment has three replicas", "", weight=1)
        ok, detail = rollout_ready(dep, 3)
        c.add(ok, "Audit board Deployment is Ready", detail, weight=2)


def v5(c: Checks) -> None:
    dep, err = kjson("deployment", "site-config", "cka-kustomize")
    c.add(dep is not None, "Kustomize Deployment site-config exists", err or "found", weight=1)
    if not dep:
        return
    c.add(dep.get("spec", {}).get("replicas") == 2, "Deployment has two replicas",
          f"replicas={dep.get('spec', {}).get('replicas')}", weight=1)
    web = container_named(pod_spec(dep), "web") or first_container(pod_spec(dep))
    c.add(bool(web) and web.get("image") == "nginx:1.27", "Image is nginx:1.27",
          f"image={(web or {}).get('image')!r}", weight=2)
    labels = dep.get("metadata", {}).get("labels", {}) or {}
    c.add(labels.get("managed-by") == "kustomize", "Deployment has label managed-by=kustomize",
          f"labels={labels}", weight=1)
    ok, detail = rollout_ready(dep, 2)
    c.add(ok, "site-config Deployment is Ready", detail, weight=2)


def v6(c: Checks) -> None:
    crd, err = kjson("customresourcedefinition", "compliancechecks.governance.labs")
    c.add(crd is not None, "ComplianceCheck CRD is installed", err or "found", weight=1)
    if crd:
        cond = next((x for x in crd.get("status", {}).get("conditions", []) or []
                     if x.get("type") == "Established"), {})
        c.add(cond.get("status") == "True", "ComplianceCheck CRD is Established",
              f"status={cond.get('status')!r}", weight=1)
        c.add(crd.get("spec", {}).get("names", {}).get("kind") == "ComplianceCheck", "CRD kind is ComplianceCheck", "", weight=1)
    obj, oerr = kjson("compliancechecks.governance.labs", "monthly-review", "cka-governance")
    c.add(obj is not None, "ComplianceCheck monthly-review exists", oerr or "found", weight=1)
    if obj:
        c.add((obj.get("spec") or {}).get("interval") == "monthly", "spec.interval is monthly", "", weight=1)
        c.add((obj.get("spec") or {}).get("owner") == "platform-team", "spec.owner is platform-team", "", weight=1)


def v7(c: Checks) -> None:
    text, err = file_text("/course/cka/07/kubeadm-ha.yaml")
    c.add(text is not None, "kubeadm-ha.yaml exists", err or "found", weight=1)
    if text is None:
        return
    try:
        docs = load_yaml_all(text)
    except Exception as exc:
        c.add(False, "kubeadm-ha.yaml is valid YAML", str(exc), weight=2)
        return
    c.add(bool(docs), "kubeadm-ha.yaml has YAML documents", f"{len(docs)} document(s)", weight=1)
    cfg = next((d for d in docs if isinstance(d, dict) and d.get("kind") == "ClusterConfiguration"), None)
    c.add(cfg is not None, "File contains a ClusterConfiguration", "kind=ClusterConfiguration", weight=2)
    if not cfg:
        return
    c.add(str(cfg.get("apiVersion", "")).startswith("kubeadm.k8s.io/"), "apiVersion is kubeadm.k8s.io", f"apiVersion={cfg.get('apiVersion')!r}", weight=1)
    c.add(str(cfg.get("kubernetesVersion", "")).lstrip("v") == "1.37.4", "Kubernetes version is 1.37.4",
          f"kubernetesVersion={cfg.get('kubernetesVersion')!r}", weight=1)
    c.add(cfg.get("controlPlaneEndpoint") == "api.labs.local:6443", "controlPlaneEndpoint is api.labs.local:6443",
          f"controlPlaneEndpoint={cfg.get('controlPlaneEndpoint')!r}", weight=2)
    net = cfg.get("networking") or {}
    c.add(net.get("podSubnet") == "10.244.0.0/16", "podSubnet is 10.244.0.0/16", f"podSubnet={net.get('podSubnet')!r}", weight=1)
    c.add(net.get("serviceSubnet") == "10.96.0.0/12", "serviceSubnet is 10.96.0.0/12", f"serviceSubnet={net.get('serviceSubnet')!r}", weight=1)


def v8(c: Checks) -> None:
    text, err = file_text("/course/cka/08/certificates.txt")
    c.add(text is not None and bool(text.strip()), "Certificate report file exists", err or "found", weight=1)
    if text:
        upper = text.upper()
        c.add("CERTIFICATE" in upper and "EXPIRES" in upper, "Report contains certificate expiry table",
              "headers found", weight=2)
        c.add(all(name in text for name in ("apiserver", "etcd-server", "admin.conf")),
              "Report includes apiserver, etcd-server and admin.conf entries",
              f"length={len(text)}", weight=2)
        c.add("RESIDUAL TIME" in upper or "expires" in text.lower(), "Report includes validity information", "", weight=1)


def v9(c: Checks) -> None:
    pvc, err = kjson("persistentvolumeclaim", "library-claim", "cka-storage")
    c.add(pvc is not None, "PVC library-claim exists", err or "found", weight=1)
    if pvc:
        c.add(pvc.get("status", {}).get("phase") == "Bound", "PVC is Bound", f"phase={pvc.get('status', {}).get('phase')!r}", weight=2)
        c.add(pvc.get("spec", {}).get("storageClassName") in (None, ""), "PVC has empty storageClassName", "", weight=1)
        c.add("ReadWriteOnce" in (pvc.get("spec", {}).get("accessModes") or []), "PVC is ReadWriteOnce", "", weight=1)
        c.add(same_quantity((pvc.get("spec", {}).get("resources", {}).get("requests", {}) or {}).get("storage"), "500Mi"), "PVC requests 500Mi", "", weight=1)
    pod, perr = kjson("pod", "catalog-reader", "cka-storage")
    c.add(pod is not None, "Pod catalog-reader exists", perr or "found", weight=1)
    if pod:
        spec = pod.get("spec", {}) or {}
        claims = [v.get("persistentVolumeClaim", {}).get("claimName") for v in (spec.get("volumes") or []) if "persistentVolumeClaim" in v]
        c.add("library-claim" in claims, "Pod references library-claim", f"claims={claims}", weight=1)
        cont = first_container(spec)
        c.add(bool(cont) and any(m.get("mountPath") == "/library" for m in (cont.get("volumeMounts") or [])), "Pod mounts the claim at /library", "", weight=1)
        c.add(pod.get("status", {}).get("phase") == "Running" and pod_ready(pod), "Catalog reader is Running and Ready", "", weight=1)


def v10(c: Checks) -> None:
    sc, err = kjson("storageclass", "deferred-reports")
    c.add(sc is not None, "StorageClass deferred-reports exists", err or "found", weight=1)
    if sc:
        c.add(sc.get("provisioner") == "kubernetes.io/no-provisioner", "Provisioner is kubernetes.io/no-provisioner",
              f"provisioner={sc.get('provisioner')!r}", weight=1)
        c.add(sc.get("volumeBindingMode") == "WaitForFirstConsumer", "volumeBindingMode is WaitForFirstConsumer",
              f"mode={sc.get('volumeBindingMode')!r}", weight=2)
        c.add(sc.get("reclaimPolicy") == "Retain", "reclaimPolicy is Retain", f"reclaim={sc.get('reclaimPolicy')!r}", weight=1)
    pvc, perr = kjson("persistentvolumeclaim", "report-claim", "cka-storage")
    c.add(pvc is not None, "PVC report-claim exists", perr or "found", weight=1)
    if pvc:
        c.add(pvc.get("status", {}).get("phase") == "Bound", "report-claim is Bound", f"phase={pvc.get('status', {}).get('phase')!r}", weight=2)
        c.add(pvc.get("spec", {}).get("storageClassName") == "deferred-reports", "PVC uses class deferred-reports", "", weight=1)
        c.add(same_quantity((pvc.get("spec", {}).get("resources", {}).get("requests", {}) or {}).get("storage"), "500Mi"), "PVC requests 500Mi", "", weight=1)
    pod, oerr = kjson("pod", "report-reader", "cka-storage")
    c.add(pod is not None, "Pod report-reader exists", oerr or "found", weight=1)
    if pod:
        spec = pod.get("spec", {}) or {}
        claims = [v.get("persistentVolumeClaim", {}).get("claimName") for v in (spec.get("volumes") or []) if "persistentVolumeClaim" in v]
        c.add("report-claim" in claims, "Pod references report-claim", "", weight=1)
        cont = first_container(spec)
        c.add(bool(cont) and any(m.get("mountPath") == "/reports" for m in (cont.get("volumeMounts") or [])), "Pod mounts the claim at /reports", "", weight=1)
        c.add(pod.get("status", {}).get("phase") == "Running" and pod_ready(pod), "Report reader is Running and Ready", "", weight=1)


def v11(c: Checks) -> None:
    dep, err = kjson("deployment", "payments-api", "cka-workloads")
    c.add(dep is not None, "Deployment payments-api exists", err or "found", weight=1)
    if not dep:
        return
    web = container_named(pod_spec(dep), "web") or first_container(pod_spec(dep))
    c.add(bool(web) and web.get("image") == "nginx:1.25", "payments-api is back on the revision 1 image nginx:1.25",
          f"image={(web or {}).get('image')!r}", weight=3)
    c.add(dep.get("spec", {}).get("replicas") == 2, "Deployment still has two replicas", "", weight=1)
    revisions = (dep.get("metadata", {}).get("annotations", {}) or {}).get("deployment.kubernetes.io/revision")
    c.add(str(revisions).isdigit() and int(revisions) >= 3, "Deployment has a newer revision after rollback",
          f"revision={revisions!r}", weight=1)
    ok, detail = rollout_ready(dep, 2)
    c.add(ok, "Rolled-back Deployment is Ready", detail, weight=2)


def v12(c: Checks) -> None:
    hpa, err = kjson("horizontalpodautoscaler", "render-hpa", "cka-workloads")
    c.add(hpa is not None, "HPA render-hpa exists", err or "found", weight=1)
    if hpa:
        c.add(hpa.get("apiVersion") == "autoscaling/v2", "HPA uses autoscaling/v2", f"apiVersion={hpa.get('apiVersion')!r}", weight=1)
        target = hpa.get("spec", {}).get("scaleTargetRef", {}) or {}
        c.add(target.get("kind") == "Deployment" and target.get("name") == "render-worker" and target.get("apiVersion") == "apps/v1",
              "HPA targets Deployment render-worker", f"target={target}", weight=1)
        c.add(hpa.get("spec", {}).get("minReplicas") == 2, "HPA minReplicas is 2", f"minReplicas={hpa.get('spec', {}).get('minReplicas')!r}", weight=1)
        c.add(hpa.get("spec", {}).get("maxReplicas") == 5, "HPA maxReplicas is 5", f"maxReplicas={hpa.get('spec', {}).get('maxReplicas')!r}", weight=1)
        c.add(_metric_cpu_utilization(hpa) == 60, "CPU target is 60%",
              f"averageUtilization={_metric_cpu_utilization(hpa)!r}", weight=2)
    dep, derr = kjson("deployment", "render-worker", "cka-workloads")
    c.add(dep is not None, "Target Deployment render-worker exists", derr or "found", weight=1)


def v13(c: Checks) -> None:
    node, err = kjson("node", "labs-worker-1")
    c.add(node is not None, "Node labs-worker-1 exists", err or "found", weight=1)
    if node:
        c.add((node.get("metadata", {}).get("labels", {}) or {}).get("tier") == "fast",
              "Node labs-worker-1 has label tier=fast", "", weight=2)
    pod, perr = kjson("pod", "fast-cache", "cka-scheduling")
    c.add(pod is not None, "Pod fast-cache exists", perr or "found", weight=1)
    if not pod:
        return
    spec = pod.get("spec", {}) or {}
    found = False
    for term in ((spec.get("affinity") or {}).get("nodeAffinity", {}).get("requiredDuringSchedulingIgnoredDuringExecution", {}) or {}).get("nodeSelectorTerms", []) or []:
        for expr in term.get("matchExpressions", []) or []:
            if expr.get("key") == "tier" and expr.get("operator") == "In" and "fast" in (expr.get("values") or []):
                found = True
    c.add(found, "Pod has required node affinity tier In [fast]", "matchExpressions found" if found else "missing", weight=2)
    c.add(spec.get("nodeName") == "labs-worker-1", "Pod is scheduled on labs-worker-1", f"nodeName={spec.get('nodeName')!r}", weight=2)
    c.add(pod.get("status", {}).get("phase") == "Running" and pod_ready(pod), "fast-cache is Running and Ready", "", weight=1)


def v14(c: Checks) -> None:
    dep, err = kjson("deployment", "checkout-worker", "cka-troubleshoot")
    c.add(dep is not None, "Deployment checkout-worker exists", err or "found", weight=1)
    if not dep:
        return
    c.add(dep.get("spec", {}).get("replicas") == 2, "Deployment has two replicas", "", weight=1)
    worker = container_named(pod_spec(dep), "worker") or first_container(pod_spec(dep))
    c.add(bool(worker) and worker.get("image") == "busybox:1.36", "Worker still uses busybox:1.36",
          f"image={(worker or {}).get('image')!r}", weight=1)
    ok, detail = rollout_ready(dep, 2)
    c.add(ok, "Checkout worker Deployment is Ready", detail, weight=2)
    if ok:
        p = kube("-n", "cka-troubleshoot", "exec", "deployment/checkout-worker", "--",
                 "cat", "/etc/checkout/config.json", timeout=20)
        good = False
        retry = None
        if p.returncode == 0:
            try:
                data = json.loads(p.stdout)
                good = True
                retry = (data.get("retryLimit") if isinstance(data, dict) else None)
            except Exception:
                pass
        c.add(good and retry == 4, "Worker reads config.json with retryLimit 4",
              f"rc={p.returncode}, retryLimit={retry!r}, {((p.stderr or '')[:90])}", weight=2)


def v15(c: Checks) -> None:
    svc, err = kjson("service", "payments-api", "cka-troubleshoot")
    c.add(svc is not None, "Service payments-api exists", err or "found", weight=1)
    if svc:
        ports = svc.get("spec", {}).get("ports", []) or []
        c.add(any(p.get("port") == 80 for p in ports), "Service keeps port 80", f"ports={ports}", weight=1)
        c.add(_endpoint_addresses("cka-troubleshoot", "payments-api") >= 2,
              "Service has two ready endpoints", f"endpoints={_endpoint_addresses('cka-troubleshoot', 'payments-api')}", weight=2)
    dns = _probe_until(lambda: (lambda p: (p.returncode == 0, (p.stdout + p.stderr)[-120:]))(
        kube("-n", "cka-troubleshoot", "exec", "netcheck", "--", "nslookup",
             "payments-api.cka-troubleshoot.svc.cluster.local", timeout=15)), attempts=5)
    c.add(dns[0], "Service DNS name resolves from netcheck", dns[1], weight=1)
    def http_ok():
        p = kube("-n", "cka-troubleshoot", "exec", "netcheck", "--", "wget", "-q", "-T", "2", "-O", "-",
                 "http://payments-api.cka-troubleshoot.svc.cluster.local", timeout=15)
        return p.returncode == 0 and "welcome to nginx" in p.stdout.lower(), (p.stdout + p.stderr)[-160:]
    got = _probe_until(http_ok, attempts=6)
    c.add(got[0], "Service URL returns the nginx welcome page", got[1], weight=3)


def v16(c: Checks) -> None:
    database, derr = kjson("deployment", "database", "cka-net")
    c.add(database is not None, "Database Deployment exists", derr or "found", weight=1)
    labels = (database or {}).get("spec", {}).get("template", {}).get("metadata", {}).get("labels", {}) or {}
    policies, perr = kjson_list("networkpolicy", ns="cka-net")
    selecting = []
    for policy in policies:
        spec = policy.get("spec", {}) or {}
        if "Ingress" not in (spec.get("policyTypes") or []):
            continue
        psel = (spec.get("podSelector") or {}).get("matchLabels") or {}
        if psel and selector_matches(psel, labels):
            selecting.append(policy)
    c.add(bool(selecting), "A NetworkPolicy selects database and covers Ingress",
          perr or f"{len(selecting)} matching policy(s)", weight=2)
    allow = _probe_until(lambda: (lambda p: (p.returncode == 0 and "nginx" in p.stdout.lower(),
                                            (p.stdout + p.stderr)[-140:]))(
        kube("-n", "cka-net", "exec", "deployment/api", "--", "wget", "-q", "-T", "2", "-O", "-",
             "http://database.cka-net.svc.cluster.local", timeout=15)), attempts=6)
    c.add(allow[0], "api can reach database on TCP 80", allow[1], weight=2)
    deny = _probe_until(lambda: (lambda p: (p.returncode != 0 or "nginx" not in p.stdout.lower(),
                                             (p.stdout + p.stderr)[-120:]))(
        kube("-n", "cka-net", "exec", "deployment/outsider", "--", "wget", "-q", "-T", "2", "-O", "-",
             "http://database.cka-net.svc.cluster.local", timeout=15)), attempts=6)
    c.add(deny[0], "outsider is blocked from database on TCP 80", deny[1], weight=3)


def _cond_true(conditions: list, kind: str) -> bool:
    return any(c.get("type") == kind and c.get("status") == "True" for c in conditions or [])


def v17(c: Checks) -> None:
    gw, err = kjson("gateway", "edge", "cka-gateway")
    c.add(gw is not None, "Gateway edge exists in cka-gateway", err or "found", weight=1)
    if gw:
        spec = gw.get("spec", {}) or {}
        c.add(spec.get("gatewayClassName") == "nginx", "Gateway uses class nginx",
              f"class={spec.get('gatewayClassName')!r}", weight=1)
        listener_ok = any(l.get("protocol") == "HTTP" and l.get("port") == 80 for l in (spec.get("listeners") or []))
        c.add(listener_ok, "Gateway has an HTTP listener on port 80", f"listeners={spec.get('listeners')}", weight=1)
        same = False
        for listener in spec.get("listeners") or []:
            from_ = (((listener.get("allowedRoutes") or {}).get("namespaces") or {}).get("from"))
            if from_ == "Same":
                same = True
        c.add(same, "Listener allows routes from the same namespace", "", weight=1)
    route, rerr = kjson("httproute", "hello-route", "cka-gateway")
    c.add(route is not None, "HTTPRoute hello-route exists", rerr or "found", weight=1)
    if route:
        rspec = route.get("spec", {}) or {}
        c.add("hello.labs.local" in (rspec.get("hostnames") or []), "HTTPRoute hostname is hello.labs.local", "", weight=1)
        c.add(any(p.get("name") == "edge" for p in rspec.get("parentRefs", []) or []), "HTTPRoute attaches to Gateway edge", "", weight=1)
        rule_ok = False
        for rule in rspec.get("rules", []) or []:
            for match in rule.get("matches", []) or []:
                path = match.get("path", {}) or {}
                if path.get("type") == "PathPrefix" and path.get("value") == "/":
                    for backend in rule.get("backendRefs", []) or []:
                        if backend.get("name") == "hello" and backend.get("port") == 80:
                            rule_ok = True
        c.add(rule_ok, "HTTPRoute sends Prefix / to Service hello:80", "", weight=2)
    # Gateway acceptance is asynchronous.
    gw_ok = False
    route_ok = False
    for _ in range(15):
        g, _ = kjson("gateway", "edge", "cka-gateway")
        r, _ = kjson("httproute", "hello-route", "cka-gateway")
        gw_status = (g or {}).get("status", {}) or {}
        gw_conds = gw_status.get("conditions", []) or []
        listeners = gw_status.get("listeners", []) or []
        gw_ok = _cond_true(gw_conds, "Accepted") or _cond_true(gw_conds, "Programmed") or any(
            _cond_true(l.get("conditions", []) or [], "Accepted") for l in listeners)
        route_ok = False
        for parent in ((r or {}).get("status", {}) or {}).get("parents", []) or []:
            if _cond_true(parent.get("conditions", []) or [], "Accepted") and _cond_true(parent.get("conditions", []) or [], "ResolvedRefs"):
                route_ok = True
        if gw_ok and route_ok:
            break
        time.sleep(1)
    c.add(gw_ok, "Gateway reports Accepted/Programmed", "", weight=1)
    c.add(route_ok, "HTTPRoute is Accepted with resolved references", "", weight=1)
    # NGINX Gateway Fabric creates a data-plane Service and Pod asynchronously.
    # Wait for the proxy Pod to be Ready before probing a NodePort; the default
    # externalTrafficPolicy is Local, so only its node will answer.
    for _ in range(30):
        gw_pods, _ = kjson_list("pod", ns="cka-gateway")
        if any(pod_ready(p) and p.get("metadata", {}).get("name", "").startswith("edge-nginx")
               for p in gw_pods):
            break
        time.sleep(1)
    # NGINX Gateway Fabric creates a data-plane Service in the Gateway's namespace.
    nodeport = None
    for _ in range(20):
        svcs, _ = kjson_list("service", ns="cka-gateway")
        for svc in svcs:
            for port in svc.get("spec", {}).get("ports", []) or []:
                if port.get("nodePort") and (port.get("port") == 80 or handlename(port.get("name", ""))):
                    nodeport = port.get("nodePort")
            if nodeport:
                break
        if nodeport:
            break
        time.sleep(1)
    if nodeport:
        # NGINX Gateway Fabric's data-plane Service defaults to
        # externalTrafficPolicy: Local. Its proxy Pod may live on a worker, so
        # loopback NodePort is refused: probe each node InternalIP as well.
        nodes, _ = kjson_list("nodes")
        worker_ips, control_ips = [], []
        for node in nodes:
            ip = next((a.get("address") for a in (node.get("status", {}).get("addresses") or [])
                       if a.get("type") == "InternalIP"), None)
            if not ip:
                continue
            labels = node.get("metadata", {}).get("labels", {}) or {}
            (control_ips if "node-role.kubernetes.io/control-plane" in labels else worker_ips).append(ip)
        targets = worker_ips + control_ips + ["127.0.0.1"]
        def gateway_probe():
            for ip in targets:
                status, body = http_get(f"http://{ip}:{nodeport}/", timeout=2.0,
                                        headers={"Host": "hello.labs.local"})
                if status == 200 and "nginx" in body.lower():
                    return True, f"{ip}:{nodeport} HTTP {status}"
            return False, f"no response from {targets} on nodePort {nodeport}"
        got = _probe_until(gateway_probe, attempts=8, delay=1.0)
        c.add(got[0], "Gateway serves hello.labs.local through the data plane", got[1], weight=2)
    else:
        c.add(False, "Gateway data-plane Service exposes a NodePort", "no NodePort Service found in cka-gateway", weight=2)


def handlename(name: object) -> bool:
    # Kept as a tiny helper because the NodePort may be named http, http-80 or web.
    return any(str(name).lower().startswith(x) for x in ("http", "web", "edge"))


VALIDATORS = {i: globals()[f"v{i}"] for i in range(1, 18)}


def main() -> int:
    if len(sys.argv) != 2 or not sys.argv[1].isdigit() or int(sys.argv[1]) not in VALIDATORS:
        print(json.dumps({"passed": False, "checks": [{"ok": False, "name": "Usage",
              "detail": "cka_validators.py <1-17>"}], "summary": "Invalid scenario id"}))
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
