#!/usr/bin/env python3
"""Validators for the 17 CKAD B exercises in K8s Learning Labs.

Run inside the lab VM by the web app:  python3 /lab/app/ckadb_validators.py 4
Prints one JSON object: {"passed": bool, "checks": [...], "summary": str,
"pointsEarned": float, "maxPoints": float}.
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys
import traceback

from validators import (
    Checks, kube, kjson, kjson_list, file_text, same_quantity, container_named,
    pod_spec, first_container, rollout_ready, selector_matches, can_i,
    command_string, docker, docker_inspect, deployment_pods, pod_ready,
    http_get, _probe_until, _exec_http_ok,
)


def helm(*args: str, timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run(["helm", *args], text=True, capture_output=True, timeout=timeout)


def _int(value: object) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _tolerates_control_plane(spec: dict) -> bool:
    for tol in spec.get("tolerations") or []:
        key = tol.get("key") or ""
        operator = tol.get("operator") or "Equal"
        effect = tol.get("effect") or ""
        if effect not in ("", "NoSchedule"):
            continue
        if operator == "Exists" and key in ("", "node-role.kubernetes.io/control-plane"):
            return True
        if key == "node-role.kubernetes.io/control-plane":
            return True
    return False


# --------------------------------------------------------------------------- validators
def v1(c: Checks) -> None:
    ref = "registry.labs.local:5000/ckadb/status:v1"
    image, err = docker_inspect(ref)
    c.add(image is not None, "Status image exists locally", err or ref, weight=2)
    cfg = (image or {}).get("Config", {}) or {}
    user = str(cfg.get("User", ""))
    c.add(user.split(":")[0] == "10002", "Image runs as UID 10002", f"User={user!r}", weight=1)
    c.add("9090/tcp" in (cfg.get("ExposedPorts") or {}), "Image exposes port 9090",
          f"ExposedPorts={(cfg.get('ExposedPorts') or {}).keys()}", weight=1)
    labels = cfg.get("Labels") or {}
    c.add(labels.get("org.opencontainers.image.version") == "2.4.1",
          "Image has the version label", f"labels={labels!r}", weight=1)
    cmd = " ".join(str(x) for x in (cfg.get("Cmd") or []))
    c.add("httpd" in cmd and "9090" in cmd and "/srv" in cmd,
          "Image CMD runs BusyBox httpd on 9090 from /srv", f"Cmd={cfg.get('Cmd')!r}", weight=1)
    p = docker("run", "--rm", "--entrypoint", "cat", ref, "/srv/version.txt", timeout=25)
    c.add(p.returncode == 0 and p.stdout.strip() == "2.4.1",
          "Image contains /srv/version.txt from the builder", (p.stdout or p.stderr).strip()[-120:], weight=1)
    p = docker("run", "--rm", "--entrypoint", "cat", ref, "/srv/index.html", timeout=25)
    c.add(p.returncode == 0 and "Status page" in p.stdout,
          "Image contains /srv/index.html", (p.stdout or p.stderr).strip()[-120:], weight=1)
    dep, derr = kjson("deployment", "status-api", "ckadb-build")
    c.add(dep is not None, "Deployment status-api exists in ckadb-build", derr or "found", weight=1)
    if dep:
        web = container_named(pod_spec(dep), "web")
        c.add(bool(web) and web.get("image") == ref,
              "Container web uses the pushed status image", f"image={(web or {}).get('image')!r}", weight=1)
        c.add(_int(dep.get("spec", {}).get("replicas")) == 2, "Deployment has two replicas",
              f"replicas={dep.get('spec', {}).get('replicas')}", weight=1)
        ok, detail = rollout_ready(dep, 2)
        c.add(ok, "status-api Deployment is Ready", detail, weight=2)
    else:
        c.add(False, "Container web uses the pushed status image", "deployment missing", weight=1)


def v2(c: Checks) -> None:
    ds, err = kjson("daemonset", "node-collector", "ckadb-patterns")
    c.add(ds is not None, "DaemonSet node-collector exists in ckadb-patterns", err or "found", weight=1)
    if not ds:
        return
    spec = pod_spec(ds)
    cont = container_named(spec, "collector")
    c.add(bool(cont) and cont.get("image") == "busybox:1.36" and "collecting" in command_string(cont or {}),
          "Container collector uses busybox:1.36 and the collecting loop",
          f"image={(cont or {}).get('image')!r}, command={command_string(cont or {})[:110]!r}", weight=2)
    c.add(_tolerates_control_plane(spec), "Pod template tolerates the control-plane taint",
          f"tolerations={spec.get('tolerations')!r}", weight=2)
    nodes, _ = kjson_list("nodes")
    st = ds.get("status", {}) or {}
    desired = _int(st.get("desiredNumberScheduled")) or 0
    ready = _int(st.get("numberReady")) or 0
    c.add(desired == len(nodes) and desired >= 3,
          "DaemonSet is scheduled on every node", f"desired={desired}, nodes={len(nodes)}", weight=2)
    c.add(desired > 0 and ready == desired, "All DaemonSet Pods are Ready",
          f"numberReady={ready}/{desired}", weight=2)


def v3(c: Checks) -> None:
    job, err = kjson("job", "batch-import", "ckadb-jobs")
    c.add(job is not None, "Job batch-import exists in ckadb-jobs", err or "found", weight=1)
    if not job:
        return
    spec = job.get("spec", {}) or {}
    c.add(_int(spec.get("completions")) == 3, "Job completes three times",
          f"completions={spec.get('completions')}", weight=1)
    c.add(_int(spec.get("parallelism")) == 1, "Only one Pod runs at a time",
          f"parallelism={spec.get('parallelism')}", weight=1)
    c.add(_int(spec.get("backoffLimit")) == 2, "backoffLimit is 2",
          f"backoffLimit={spec.get('backoffLimit')}", weight=1)
    ps = spec.get("template", {}).get("spec", {}) or {}
    cont = container_named(ps, "import")
    c.add(bool(cont) and cont.get("image") == "busybox:1.36"
          and "imported-batch" in command_string(cont or {}),
          "Container import uses busybox:1.36 and prints imported-batch",
          f"image={(cont or {}).get('image')!r}", weight=2)
    conditions = (job.get("status", {}) or {}).get("conditions", []) or []
    complete = any(x.get("type") == "Complete" and x.get("status") == "True" for x in conditions)
    c.add(complete, "Job has a Complete condition", f"succeeded={(job.get('status') or {}).get('succeeded')}", weight=2)
    c.add(_int((job.get("status", {}) or {}).get("succeeded")) == 3,
          "Three successful completions are recorded",
          f"succeeded={(job.get('status') or {}).get('succeeded')}", weight=1)
    pods, _ = kjson_list("pods", ns="ckadb-jobs", selector="job-name=batch-import")
    logs = ""
    for pod in pods:
        p = kube("-n", "ckadb-jobs", "logs", pod.get("metadata", {}).get("name", ""), timeout=20)
        logs += p.stdout or ""
    c.add("imported-batch" in logs, "Job Pods printed imported-batch", logs[-160:], weight=1)


def v4(c: Checks) -> None:
    pod, err = kjson("pod", "proof-reader", "ckadb-patterns")
    c.add(pod is not None, "Pod proof-reader exists in ckadb-patterns", err or "found", weight=1)
    if not pod:
        return
    spec = pod.get("spec", {}) or {}
    volumes = spec.get("volumes", []) or []
    scratch = next((v for v in volumes if v.get("name") == "scratch"), None)
    ed = (scratch or {}).get("emptyDir") or {}
    c.add(ed.get("medium") == "Memory", "emptyDir scratch is memory-backed",
          f"emptyDir={ed!r}", weight=2)
    c.add(same_quantity(ed.get("sizeLimit"), "64Mi"), "emptyDir sizeLimit is 64Mi",
          f"sizeLimit={ed.get('sizeLimit')!r}", weight=1)
    cont = container_named(spec, "reader")
    c.add(bool(cont) and cont.get("image") == "busybox:1.36" and "/scratch" in command_string(cont or {}),
          "Container reader uses busybox:1.36 and writes to /scratch",
          f"image={(cont or {}).get('image')!r}", weight=2)
    mounts = (cont or {}).get("volumeMounts", []) or []
    c.add(any(m.get("name") == "scratch" and m.get("mountPath") == "/scratch" for m in mounts),
          "scratch is mounted at /scratch", f"mounts={mounts!r}", weight=1)
    c.add((pod.get("status", {}) or {}).get("phase") == "Running" and pod_ready(pod),
          "proof-reader Pod is Running and Ready",
          f"phase={(pod.get('status') or {}).get('phase')}", weight=2)


def v5(c: Checks) -> None:
    dep, err = kjson("deployment", "payments", "ckadb-deploy")
    c.add(dep is not None, "Deployment payments exists in ckadb-deploy", err or "found", weight=1)
    if not dep:
        return
    cont = first_container(pod_spec(dep))
    image = (cont or {}).get("image")
    c.add(image == "nginx:1.30-alpine", "payments is back on the revision-1 image nginx:1.30-alpine",
          f"image={image!r}", weight=3)
    c.add(_int(dep.get("spec", {}).get("replicas")) == 2, "Deployment keeps two replicas",
          f"replicas={dep.get('spec', {}).get('replicas')}", weight=1)
    ok, detail = rollout_ready(dep, 2)
    c.add(ok, "payments Deployment is Ready", detail, weight=2)


def v6(c: Checks) -> None:
    st = helm("status", "pulse", "-n", "ckadb-helm")
    c.add(st.returncode == 0, "Helm release pulse exists in ckadb-helm",
          (st.stderr or st.stdout).strip().splitlines()[-1][:160] if (st.stderr or st.stdout) else "", weight=2)
    dep, err = kjson("deployment", "pulse", "ckadb-helm")
    c.add(dep is not None, "Deployment pulse exists in ckadb-helm", err or "found", weight=1)
    if dep:
        cont = first_container(pod_spec(dep))
        c.add((cont or {}).get("image") == "nginx:1.31-alpine",
              "pulse uses nginx:1.31-alpine", f"image={(cont or {}).get('image')!r}", weight=2)
        c.add(_int(dep.get("spec", {}).get("replicas")) == 3, "pulse has three replicas",
              f"replicas={dep.get('spec', {}).get('replicas')}", weight=1)
        ok, detail = rollout_ready(dep, 3)
        c.add(ok, "pulse Deployment is Ready", detail, weight=2)
    svc, serr = kjson("service", "pulse", "ckadb-helm")
    c.add(svc is not None, "Service pulse exists in ckadb-helm", serr or "found", weight=1)


def v7(c: Checks) -> None:
    dep, err = kjson("deployment", "cyan-web", "ckadb-deploy")
    c.add(dep is not None, "Deployment cyan-web exists in ckadb-deploy", err or "found", weight=1)
    if not dep:
        return
    cont = first_container(pod_spec(dep))
    c.add((cont or {}).get("image") == "nginx:1.31-alpine",
          "cyan-web uses nginx:1.31-alpine", f"image={(cont or {}).get('image')!r}", weight=2)
    c.add(_int(dep.get("spec", {}).get("replicas")) == 2, "cyan-web has two replicas",
          f"replicas={dep.get('spec', {}).get('replicas')}", weight=1)
    labels = (dep.get("metadata", {}) or {}).get("labels", {}) or {}
    c.add(labels.get("tier") == "cyan", "cyan-web carries tier=cyan", f"labels={labels!r}", weight=1)
    ok, detail = rollout_ready(dep, 2)
    c.add(ok, "cyan-web Deployment is Ready", detail, weight=2)


def v8(c: Checks) -> None:
    dep, err = kjson("deployment", "slow-api", "ckadb-observe")
    c.add(dep is not None, "Deployment slow-api exists in ckadb-observe", err or "found", weight=1)
    if not dep:
        return
    web = container_named(pod_spec(dep), "web")
    sp = (web or {}).get("startupProbe") or {}
    hg = sp.get("httpGet") or {}
    c.add(hg.get("path") == "/healthz" and str(hg.get("port")) == "8080",
          "startupProbe GETs /healthz on port 8080", f"startupProbe={sp!r}", weight=2)
    c.add(_int(sp.get("periodSeconds")) == 2 and _int(sp.get("failureThreshold")) == 12,
          "startupProbe polls every 2s and tolerates 12 failures",
          f"periodSeconds={sp.get('periodSeconds')}, failureThreshold={sp.get('failureThreshold')}", weight=1)
    rp = (web or {}).get("readinessProbe") or {}
    rh = rp.get("httpGet") or {}
    c.add(rh.get("path") == "/ready" and str(rh.get("port")) == "8080",
          "readinessProbe GETs /ready on port 8080", f"readinessProbe={rp!r}", weight=2)
    ok, detail = rollout_ready(dep, 1)
    c.add(ok, "slow-api Deployment is Ready", detail, weight=2)
    pods = [p for p in deployment_pods(dep, "ckadb-observe")
            if not (p.get("metadata", {}) or {}).get("deletionTimestamp")]
    restarts = 0
    for pod in pods:
        for status in (pod.get("status", {}) or {}).get("containerStatuses", []) or []:
            restarts += _int(status.get("restartCount")) or 0
    c.add(bool(pods) and restarts == 0, "The slow-api container has not restarted",
          f"pods={len(pods)}, restarts={restarts}", weight=1)


def v9(c: Checks) -> None:
    dep, err = kjson("deployment", "pricing-worker", "ckadb-observe")
    c.add(dep is not None, "Deployment pricing-worker exists in ckadb-observe", err or "found", weight=1)
    if not dep:
        return
    cont = container_named(pod_spec(dep), "worker")
    cmd = command_string(cont or {})
    c.add("config.yaml" in cmd and "price-config" not in cmd,
          "Container command reads /etc/pricing/config.yaml", f"command={cmd[:160]!r}", weight=2)
    c.add(bool(cont) and cont.get("image") == "busybox:1.36", "Container worker uses busybox:1.36",
          f"image={(cont or {}).get('image')!r}", weight=1)
    ok, detail = rollout_ready(dep, 1)
    c.add(ok, "pricing-worker Deployment is Ready", detail, weight=2)
    pods = [p for p in deployment_pods(dep, "ckadb-observe")
            if not (p.get("metadata", {}) or {}).get("deletionTimestamp")]
    restarts = 0
    for pod in pods:
        for status in (pod.get("status", {}) or {}).get("containerStatuses", []) or []:
            restarts += _int(status.get("restartCount")) or 0
    c.add(bool(pods) and restarts == 0, "The pricing-worker container stopped restarting",
          f"pods={len(pods)}, restarts={restarts}", weight=2)


def v10(c: Checks) -> None:
    cj, err = kjson("cronjob", "nightly-digest", "ckadb-observe")
    c.add(cj is not None, "CronJob nightly-digest exists in ckadb-observe", err or "found", weight=1)
    text, _ = file_text("/course/ckadb/10/cronjob.yaml")
    c.add(text is not None and "batch/v1beta1" not in text and "batch/v1" in text,
          "The manifest uses the supported batch/v1 API", "", weight=1)
    if not cj:
        return
    spec = cj.get("spec", {}) or {}
    c.add(spec.get("schedule") == "0 3 * * *", "Schedule is 0 3 * * *",
          f"schedule={spec.get('schedule')!r}", weight=1)
    ps = spec.get("jobTemplate", {}).get("spec", {}).get("template", {}).get("spec", {}) or {}
    cont = container_named(ps, "digest")
    c.add(bool(cont) and cont.get("image") == "busybox:1.36"
          and "daily-digest" in command_string(cont or {}),
          "Container digest uses busybox:1.36 and echoes daily-digest",
          f"image={(cont or {}).get('image')!r}", weight=2)


def v11(c: Checks) -> None:
    cm, err = kjson("configmap", "notifier-settings", "ckadb-config")
    c.add(cm is not None, "ConfigMap notifier-settings exists in ckadb-config", err or "found", weight=1)
    if cm:
        data = cm.get("data", {}) or {}
        c.add(data.get("SMTP_HOST") == "mail.labs.local" and data.get("SMTP_PORT") == "2525"
              and data.get("FROM_ADDRESS") == "alerts@labs.local",
              "ConfigMap has the three keys from settings.env", f"data={data!r}", weight=2)
    dep, derr = kjson("deployment", "notifier", "ckadb-config")
    c.add(dep is not None, "Deployment notifier exists in ckadb-config", derr or "found", weight=1)
    if dep:
        app = container_named(pod_spec(dep), "app")
        envfrom = (app or {}).get("envFrom", []) or []
        c.add(any((e.get("configMapRef") or {}).get("name") == "notifier-settings" for e in envfrom),
              "envFrom references the notifier-settings ConfigMap", f"envFrom={envfrom!r}", weight=2)
        c.add(any((e.get("secretRef") or {}).get("name") == "notifier-credentials" for e in envfrom),
              "envFrom references the notifier-credentials Secret", f"envFrom={envfrom!r}", weight=2)
        ok, detail = rollout_ready(dep, 1)
        c.add(ok, "notifier Deployment is Ready", detail, weight=1)


def v12(c: Checks) -> None:
    lr, err = kjson("limitrange", "team-defaults", "ckadb-config")
    c.add(lr is not None, "LimitRange team-defaults exists in ckadb-config", err or "found", weight=1)
    if lr:
        items = (lr.get("spec", {}) or {}).get("limits", []) or []
        item = next((x for x in items if x.get("type") == "Container"), {}) or {}
        default = item.get("default", {}) or {}
        request = item.get("defaultRequest", {}) or {}
        c.add(same_quantity(default.get("cpu"), "300m") and same_quantity(default.get("memory"), "128Mi"),
              "LimitRange default limits are 300m CPU / 128Mi memory",
              f"default={default!r}", weight=2)
        c.add(same_quantity(request.get("cpu"), "100m") and same_quantity(request.get("memory"), "64Mi"),
              "LimitRange default requests are 100m CPU / 64Mi memory",
              f"defaultRequest={request!r}", weight=2)
    dep, derr = kjson("deployment", "tiny-api", "ckadb-config")
    c.add(dep is not None, "Deployment tiny-api exists in ckadb-config", derr or "found", weight=1)
    if dep:
        ok, detail = rollout_ready(dep, 2)
        c.add(ok, "tiny-api Deployment is Ready", detail, weight=1)
        pods = deployment_pods(dep, "ckadb-config")
        got_requests = got_limits = False
        if pods:
            cont = first_container((pods[0].get("spec") or {}))
            res = (cont or {}).get("resources", {}) or {}
            req, lim = res.get("requests", {}) or {}, res.get("limits", {}) or {}
            got_requests = same_quantity(req.get("cpu"), "100m") and same_quantity(req.get("memory"), "64Mi")
            got_limits = same_quantity(lim.get("cpu"), "300m") and same_quantity(lim.get("memory"), "128Mi")
            c.add(got_requests, "A tiny-api Pod received the default requests",
                  f"requests={req!r}", weight=2)
            c.add(got_limits, "A tiny-api Pod received the default limits",
                  f"limits={lim!r}", weight=2)
        else:
            c.add(False, "A tiny-api Pod received the default requests", "no pods", weight=2)
            c.add(False, "A tiny-api Pod received the default limits", "no pods", weight=2)


def v13(c: Checks) -> None:
    sa, err = kjson("serviceaccount", "pod-reader", "ckadb-security")
    c.add(sa is not None, "ServiceAccount pod-reader exists in ckadb-security", err or "found", weight=1)
    role, rerr = kjson("role", "pod-reader-role", "ckadb-security")
    c.add(role is not None, "Role pod-reader-role exists", rerr or "found", weight=1)
    if role:
        ok_rule = False
        for rule in role.get("rules", []) or []:
            if ("" in (rule.get("apiGroups") or []) and "pods" in (rule.get("resources") or [])
                    and {"get", "list", "watch"} <= set(rule.get("verbs") or [])):
                ok_rule = True
        c.add(ok_rule, "Role grants get/list/watch on pods only", weight=1)
    binding, berr = kjson("rolebinding", "pod-reader-binding", "ckadb-security")
    c.add(binding is not None, "RoleBinding pod-reader-binding exists", berr or "found", weight=1)
    if binding:
        ref = binding.get("roleRef", {}) or {}
        c.add(ref.get("kind") == "Role" and ref.get("name") == "pod-reader-role",
              "RoleBinding references Role pod-reader-role", f"roleRef={ref!r}", weight=1)
        subjects = binding.get("subjects", []) or []
        c.add(any(s.get("kind") == "ServiceAccount" and s.get("name") == "pod-reader"
                  and s.get("namespace") == "ckadb-security" for s in subjects),
              "RoleBinding binds the pod-reader ServiceAccount", f"subjects={subjects!r}", weight=1)
    user = "system:serviceaccount:ckadb-security:pod-reader"
    c.add(can_i("list", "pods", "ckadb-security", user=user),
          "pod-reader can list pods in ckadb-security", weight=2)
    c.add(not can_i("delete", "pods", "ckadb-security", user=user),
          "pod-reader cannot delete pods", weight=1)


def v14(c: Checks) -> None:
    sec, err = kjson("secret", "api-token", "ckadb-security")
    c.add(sec is not None, "Secret api-token exists in ckadb-security", err or "found", weight=1)
    raw, _ = file_text("/course/ckadb/14/token.txt")
    if sec and raw is not None:
        try:
            value = base64.b64decode((sec.get("data", {}) or {}).get("token", "")).decode().strip()
        except Exception:
            value = ""
        c.add(value == raw.strip(), "Secret token matches the trimmed token.txt value",
              f"value={value[:60]!r}", weight=2)
    dep, derr = kjson("deployment", "token-client", "ckadb-security")
    c.add(dep is not None, "Deployment token-client exists in ckadb-security", derr or "found", weight=1)
    if dep:
        app = container_named(pod_spec(dep), "app")
        env = (app or {}).get("env", []) or []
        env_ok = any(e.get("name") == "API_TOKEN"
                     and ((e.get("valueFrom") or {}).get("secretKeyRef") or {}).get("name") == "api-token"
                     and ((e.get("valueFrom") or {}).get("secretKeyRef") or {}).get("key") == "token"
                     for e in env)
        c.add(env_ok, "API_TOKEN comes from Secret api-token key token", f"env={env!r}", weight=2)
        vols = pod_spec(dep).get("volumes", []) or []
        secret_vols = {v.get("name"): v for v in vols
                       if ((v.get("secret") or {}).get("secretName") == "api-token")}
        c.add(bool(secret_vols), "A volume references Secret api-token", f"volumes={list(secret_vols)!r}", weight=1)
        c.add(any(_int((v.get("secret") or {}).get("defaultMode")) == 256 for v in secret_vols.values()),
              "The Secret volume uses mode 0400 (256)", f"volumes={list(secret_vols.values())[:1]!r}", weight=1)
        mounts = (app or {}).get("volumeMounts", []) or []
        c.add(any(m.get("name") in secret_vols and m.get("mountPath") == "/etc/apitoken"
                  and m.get("readOnly") is True for m in mounts),
              "Secret mounted read-only at /etc/apitoken", f"mounts={mounts!r}", weight=2)
        ok, detail = rollout_ready(dep, 1)
        c.add(ok, "token-client Deployment is Ready", detail, weight=1)


def v15(c: Checks) -> None:
    svc, err = kjson("service", "report", "ckadb-net")
    c.add(svc is not None, "Service report exists in ckadb-net", err or "found", weight=1)
    ep, eerr = kjson("endpoints", "report", "ckadb-net")
    addresses = 0
    if ep:
        for subset in ep.get("subsets", []) or []:
            addresses += len(subset.get("addresses", []) or [])
    c.add(addresses > 0, "Service report has Endpoints", f"addresses={addresses} {eerr}", weight=2)
    dep, derr = kjson("deployment", "report", "ckadb-net")
    c.add(dep is not None, "Deployment report exists", derr or "found", weight=1)
    if dep:
        ok, detail = rollout_ready(dep, 1)
        c.add(ok, "report Deployment is Ready", detail, weight=1)
    reachable, rdetail = _probe_until(
        lambda: _exec_http_ok("ckadb-net", "client", "http://report.ckadb-net.svc.cluster.local/"),
        attempts=8, delay=1.0)
    c.add(reachable, "client can reach report.ckadb-net.svc.cluster.local", rdetail, weight=3)


def v16(c: Checks) -> None:
    policies, perr = kjson_list("networkpolicy", ns="ckadb-net")
    policy = next((p for p in policies if (p.get("metadata", {}) or {}).get("name") == "strict-egress"), None)
    c.add(policy is not None, "NetworkPolicy strict-egress exists in ckadb-net", perr or "found", weight=1)
    if not policy:
        return
    spec = policy.get("spec", {}) or {}
    selector = (spec.get("podSelector", {}) or {}).get("matchLabels", {}) or {}
    c.add(selector.get("app") == "strict-client", "Policy selects app=strict-client", f"selector={selector!r}", weight=1)
    c.add((spec.get("policyTypes") or []) == ["Egress"], "Policy applies to Egress only",
          f"policyTypes={spec.get('policyTypes')!r}", weight=1)
    egress = spec.get("egress", []) or []

    def _port(rule, proto, port):
        for p in rule.get("ports", []) or []:
            if str(p.get("protocol", "TCP")).upper() == proto and str(p.get("port")) == str(port):
                return True
        return False

    dns_ok = False
    report_ok = False
    for rule in egress:
        for peer in rule.get("to", []) or []:
            ns_sel = (peer.get("namespaceSelector") or {}).get("matchLabels", {}) or {}
            if ns_sel.get("kubernetes.io/metadata.name") == "kube-system":
                if _port(rule, "UDP", 53) and _port(rule, "TCP", 53):
                    dns_ok = True
            pod_sel = (peer.get("podSelector") or {}).get("matchLabels", {}) or {}
            if pod_sel.get("app") == "report" and _port(rule, "TCP", 80):
                report_ok = True
    c.add(dns_ok, "Egress allows DNS to kube-system on UDP and TCP 53", f"egress={egress!r}"[:400], weight=2)
    c.add(report_ok, "Egress allows app=report on TCP 80", "", weight=2)

    dns = kube("-n", "ckadb-net", "exec", "deployment/strict-client", "--",
               "nslookup", "report.ckadb-net.svc.cluster.local", timeout=25)
    c.add(dns.returncode == 0, "DNS lookups still work from strict-client",
          ((dns.stdout or "") + (dns.stderr or "")).strip()[-160:], weight=2)
    allowed, adetail = _probe_until(
        lambda: _exec_http_ok("ckadb-net", "strict-client", "http://report.ckadb-net.svc.cluster.local/"),
        attempts=8, delay=1.0)
    c.add(allowed, "HTTP to report still works from strict-client", adetail, weight=2)
    denied, ddetail = _probe_until(
        lambda: (lambda ok, text: (not ok, text))(
            *_exec_http_ok("ckadb-net", "strict-client", "http://decoy.ckadb-net.svc.cluster.local/")),
        attempts=5, delay=1.0)
    c.add(denied, "HTTP to decoy is denied from strict-client", ddetail, weight=3)


def v17(c: Checks) -> None:
    ing, err = kjson("ingress", "portal", "ckadb-net")
    c.add(ing is not None, "Ingress portal exists in ckadb-net", err or "found", weight=1)
    if not ing:
        return
    ann = (ing.get("metadata", {}) or {}).get("annotations", {}) or {}
    cls = ing.get("spec", {}).get("ingressClassName") or ann.get("kubernetes.io/ingress.class")
    c.add(cls == "nginx", "Ingress uses the nginx class", f"class={cls!r}", weight=1)
    found = {}
    for rule in ing.get("spec", {}).get("rules", []) or []:
        if rule.get("host") != "portal.labs.local":
            continue
        for p in (rule.get("http") or {}).get("paths", []) or []:
            svc = ((p.get("backend") or {}).get("service") or {})
            port = (svc.get("port") or {})
            found[p.get("path")] = (p.get("pathType"), svc.get("name"), port.get("number"), port.get("name"))
    c.add(found.get("/", [None])[0] == "Prefix" and found.get("/", [None, None])[1] == "shop"
          and (found.get("/", [None, None, None])[2] == 80 or found.get("/", [None, None, None, None])[3] == "http"),
          "Host portal.labs.local routes / to Service shop port 80", f"paths={found!r}", weight=2)
    c.add(found.get("/support", [None])[0] == "Prefix" and found.get("/support", [None, None])[1] == "support"
          and (found.get("/support", [None, None, None])[2] == 80 or found.get("/support", [None, None, None, None])[3] == "http"),
          "Host portal.labs.local routes /support to Service support port 80", f"paths={found!r}", weight=2)
    for path, needle, label in (("/", "Shop portal", "root path returns the shop page"),
                                 ("/support", "Support desk", "/support returns the support page")):
        ok, body = _probe_until(
            lambda path=path, needle=needle: (lambda st, b: (st == 200 and needle in b, (b or "")[:140]))(
                *http_get("http://127.0.0.1:30080" + path, timeout=4,
                          headers={"Host": "portal.labs.local"})),
            attempts=8, delay=1.0)
        c.add(ok, label, body, weight=2)


VALIDATORS = {i: globals()[f"v{i}"] for i in range(1, 18)}


def main() -> int:
    if len(sys.argv) != 2 or not sys.argv[1].isdigit() or int(sys.argv[1]) not in VALIDATORS:
        print(json.dumps({"passed": False, "checks": [{"ok": False, "name": "Usage",
              "detail": "ckadb_validators.py <1-17>"}], "summary": "Invalid scenario id"}))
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
