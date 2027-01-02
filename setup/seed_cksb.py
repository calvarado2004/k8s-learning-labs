#!/usr/bin/env python3
"""Seed the 17 CKS B exercises. Run as root via setup/cksb-seed.sh --reset."""
from __future__ import annotations

import json
import platform
import subprocess
import sys
import time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from seedlib import (apply_yaml, cleanup_learning_state, create_namespaces, kube, log,
                     make_writable, wait_pod, wait_rollout, write_tree)

COURSE = "/opt/course/cksb"
WORKER = "labs-worker-1"


def _docker(*args: str, input_text: str | None = None, timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], input=input_text, text=True,
                          capture_output=True, timeout=timeout)


def _healthy_scanner() -> bool:
    probe = subprocess.run(["curl", "-sf", "--max-time", "3", "http://127.0.0.1:18080/healthz"],
                           text=True, capture_output=True)
    return probe.returncode == 0


def ensure_scanner() -> None:
    """The CKS B image-policy exercise needs the preloaded scanner running."""
    if not _healthy_scanner():
        subprocess.run(["systemctl", "start", "cksb-trivy-scanner.service"],
                       text=True, capture_output=True)
        for _ in range(60):
            if _healthy_scanner():
                break
            time.sleep(2)
    if not _healthy_scanner():
        raise SystemExit(
            "CKS B needs the preloaded go-trivy-scanner service. It is installed by "
            "setup/cks-install.sh and baked into the golden image. Rebuild the golden "
            "image with './lab.sh recreate cksb --fresh'.")
    # Warm the vulnerability DB and the three images used by the exercise. The
    # service runs with TRIVY_SKIP_DB_UPDATE=true against the cache warmed in
    # setup/cks-install.sh, so these calls also verify the cache still works.
    for image in ("nginx:1.14.2", "busybox:1.36", "nginx:1.30.9"):
        payload = json.dumps({
            "apiVersion": "imagepolicy.k8s.io/v1alpha1",
            "kind": "ImageReview",
            "spec": {
                "containers": [{"image": image}],
                "namespace": "cksb-imagepolicy",
            },
        })
        probe = subprocess.run(
            ["curl", "-s", "--max-time", "400", "-X", "POST",
             "http://127.0.0.1:18080/scan", "-H", "Content-Type: application/json",
             "-d", payload],
            text=True, capture_output=True, timeout=420)
        if '"status"' not in (probe.stdout or ""):
            raise SystemExit(f"image policy scanner did not answer for {image}: "
                             f"{(probe.stdout or probe.stderr)[:300]}")
        log(f"scanner warm check: {image} -> {(probe.stdout or '')[:150]}")


def set_worker_kubelet_insecure() -> None:
    """Exercise 2 starts with anonymous auth enabled and AlwaysAllow."""
    read = _docker("exec", WORKER, "cat", "/var/lib/kubelet/config.yaml")
    if read.returncode != 0:
        raise SystemExit(f"could not read kubelet config in {WORKER}: {read.stderr[:300]}")
    cfg = yaml.safe_load(read.stdout)
    cfg.setdefault("authentication", {}).setdefault("anonymous", {})["enabled"] = True
    cfg["authorization"] = {"mode": "AlwaysAllow"}
    write = _docker("exec", "-i", WORKER, "sh", "-c",
                    "cat > /var/lib/kubelet/config.yaml",
                    input_text=yaml.safe_dump(cfg, sort_keys=False))
    if write.returncode != 0:
        raise SystemExit(f"could not write kubelet config in {WORKER}: {write.stderr[:300]}")
    _docker("exec", WORKER, "systemctl", "restart", "kubelet", timeout=90)
    kube("wait", "node/labs-worker-1", "--for=condition=Ready", "--timeout=150s", timeout=160)


def install_seccomp_profile() -> None:
    arch = "SCMP_ARCH_AARCH64" if platform.machine().lower() in ("aarch64", "arm64") else "SCMP_ARCH_X86_64"
    profile = {
        "defaultAction": "SCMP_ACT_ALLOW",
        "architectures": [arch],
        "syscalls": [
            {"names": ["chmod", "fchmod", "fchmodat"], "action": "SCMP_ACT_ERRNO"},
        ],
    }
    proc = _docker(
        "exec", "-i", WORKER, "sh", "-c",
        "mkdir -p /var/lib/kubelet/seccomp/profiles && "
        "cat > /var/lib/kubelet/seccomp/profiles/no-chmod.json",
        input_text=json.dumps(profile, indent=2) + "\n")
    if proc.returncode != 0:
        raise SystemExit(f"could not install seccomp profile: {proc.stderr[:300]}")


def main() -> None:
    cleanup_learning_state()
    log("checking the preloaded image policy scanner")
    ensure_scanner()

    names = {n: None for n in (
        "cksb-net", "cksb-other", "cksb-rbac", "cksb-deploy", "cksb-hardening",
        "cksb-psa", "cksb-crypto", "cksb-tokens", "cksb-micro", "cksb-partner",
        "cksb-credentials", "cksb-supply", "cksb-imagepolicy", "cksb-audit",
    )}
    names["cksb-admission"] = {"supplychain": "enforce"}
    create_namespaces(names)
    write_tree("/lab/setup/cksb-course", COURSE)
    make_writable("/opt/course")
    log("applying CKS B starting state")

    # 01 - default-deny egress: api is reachable, another namespace's service is not.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata:
  name: api
  namespace: cksb-net
spec:
  replicas: 1
  selector: {matchLabels: {app: api}}
  template:
    metadata: {labels: {app: api}}
    spec:
      containers:
      - name: web
        image: nginx:1.30.9
        ports: [{containerPort: 80}]
---
apiVersion: v1
kind: Service
metadata: {name: api, namespace: cksb-net}
spec:
  selector: {app: api}
  ports: [{port: 80, targetPort: 80}]
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: client
  namespace: cksb-net
spec:
  replicas: 1
  selector: {matchLabels: {app: client}}
  template:
    metadata: {labels: {app: client}}
    spec:
      containers:
      - name: client
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: blocked
  namespace: cksb-other
spec:
  replicas: 1
  selector: {matchLabels: {app: blocked}}
  template:
    metadata: {labels: {app: blocked}}
    spec:
      containers:
      - name: web
        image: nginx:1.30.9
        ports: [{containerPort: 80}]
---
apiVersion: v1
kind: Service
metadata: {name: blocked, namespace: cksb-other}
spec:
  selector: {app: blocked}
  ports: [{port: 80, targetPort: 80}]
''')
    wait_rollout("api", "cksb-net")
    wait_rollout("blocked", "cksb-other")

    # 02 - labs-worker-1 kubelet starts insecure (anonymous auth + AlwaysAllow).
    set_worker_kubelet_insecure()

    # 04 / 05 - RBAC starting state.
    apply_yaml('''apiVersion: v1
kind: ServiceAccount
metadata: {name: deploy-bot, namespace: cksb-rbac}
---
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRole
metadata: {name: pod-deleter}
rules:
- apiGroups: [""]
  resources: ["pods"]
  verbs: ["delete"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRoleBinding
metadata: {name: deploy-bot-pods}
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: ClusterRole
  name: pod-deleter
subjects:
- kind: ServiceAccount
  name: deploy-bot
  namespace: cksb-rbac
---
apiVersion: v1
kind: ServiceAccount
metadata: {name: billing-bot, namespace: cksb-rbac}
---
apiVersion: v1
kind: Secret
metadata: {name: payments-db, namespace: cksb-rbac}
type: Opaque
stringData: {password: payments-local-pass}
---
apiVersion: v1
kind: Secret
metadata: {name: payroll-db, namespace: cksb-rbac}
type: Opaque
stringData: {password: payroll-local-pass}
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata: {name: secret-reader, namespace: cksb-rbac}
rules:
- apiGroups: [""]
  resources: ["secrets"]
  verbs: ["get", "list"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata: {name: billing-bot-secrets, namespace: cksb-rbac}
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: Role
  name: secret-reader
subjects:
- kind: ServiceAccount
  name: billing-bot
  namespace: cksb-rbac
''')

    # 06 - a hardened Deployment that cannot write its log directory yet.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata:
  name: journal-writer
  namespace: cksb-hardening
spec:
  replicas: 1
  selector: {matchLabels: {app: journal-writer}}
  template:
    metadata: {labels: {app: journal-writer}}
    spec:
      securityContext:
        runAsNonRoot: true
        runAsUser: 20001
        seccompProfile: {type: RuntimeDefault}
      containers:
      - name: writer
        image: busybox:1.36
        command: ["sh", "-c", "mkdir -p /var/log/journal && while true; do date >> /var/log/journal/run.log; sleep 5; done"]
        securityContext:
          allowPrivilegeEscalation: false
          readOnlyRootFilesystem: true
          capabilities: {drop: ["ALL"]}
''')

    # 07 - localhost seccomp profile already present on the pinned worker.
    install_seccomp_profile()

    # 09 - Secret that must be encrypted at rest.
    apply_yaml('''apiVersion: v1
kind: Secret
metadata: {name: ledger-token, namespace: cksb-crypto}
type: Opaque
stringData: {token: ledger-secret-7731}
''')

    # 10 - ServiceAccount for a projected audience-bound token.
    apply_yaml('''apiVersion: v1
kind: ServiceAccount
metadata: {name: vault-reader, namespace: cksb-tokens}
''')

    # 11 - ingress allow-list:
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata:
  name: ledger
  namespace: cksb-micro
spec:
  replicas: 1
  selector: {matchLabels: {app: ledger}}
  template:
    metadata: {labels: {app: ledger}}
    spec:
      containers:
      - name: web
        image: nginx:1.30.9
        ports: [{containerPort: 80}]
---
apiVersion: v1
kind: Service
metadata: {name: ledger, namespace: cksb-micro}
spec:
  selector: {app: ledger}
  ports: [{port: 80, targetPort: 80}]
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: app-client
  namespace: cksb-micro
spec:
  replicas: 1
  selector: {matchLabels: {app: app}}
  template:
    metadata: {labels: {app: app}}
    spec:
      containers:
      - name: client
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: intruder
  namespace: cksb-micro
spec:
  replicas: 1
  selector: {matchLabels: {app: intruder}}
  template:
    metadata: {labels: {app: intruder}}
    spec:
      containers:
      - name: client
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: partner
  namespace: cksb-partner
spec:
  replicas: 1
  selector: {matchLabels: {app: partner}}
  template:
    metadata: {labels: {app: partner}}
    spec:
      containers:
      - name: client
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
''')
    wait_rollout("ledger", "cksb-micro")
    wait_rollout("partner", "cksb-partner")

    # 12 - Deployment with a hardcoded credential.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata:
  name: payments-api
  namespace: cksb-credentials
spec:
  replicas: 1
  selector: {matchLabels: {app: payments-api}}
  template:
    metadata: {labels: {app: payments-api}}
    spec:
      containers:
      - name: api
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
        env:
        - name: DB_PASSWORD
          value: s3cr3t-db-pass
''')
    wait_rollout("payments-api", "cksb-credentials")

    # 13 - source Deployment whose running digest must be pinned.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata:
  name: source-app
  namespace: cksb-supply
spec:
  replicas: 1
  selector: {matchLabels: {app: source-app}}
  template:
    metadata: {labels: {app: source-app}}
    spec:
      containers:
      - name: app
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
''')
    wait_rollout("source-app", "cksb-supply")

    # 17 - ServiceAccount that read one Secret; the audit log is the only clue.
    apply_yaml('''apiVersion: v1
kind: ServiceAccount
metadata: {name: night-operator, namespace: cksb-audit}
---
apiVersion: v1
kind: Secret
metadata: {name: ledger-db, namespace: cksb-audit}
type: Opaque
stringData: {password: ledger-db-secret}
---
apiVersion: v1
kind: Secret
metadata: {name: payroll-db, namespace: cksb-audit}
type: Opaque
stringData: {password: payroll-db-secret}
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata: {name: night-reader, namespace: cksb-audit}
rules:
- apiGroups: [""]
  resources: ["secrets"]
  verbs: ["get"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata: {name: night-reader-binding, namespace: cksb-audit}
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: Role
  name: night-reader
subjects:
- kind: ServiceAccount
  name: night-operator
  namespace: cksb-audit
''')
    token = kube("create", "token", "night-operator", "-n", "cksb-audit",
                 "--duration=10m", timeout=30).stdout.strip()
    read = subprocess.run(
        ["curl", "-sk", "-o", "/dev/null", "-w", "%{http_code}",
         "-H", f"Authorization: Bearer {token}",
         "https://127.0.0.1:6443/api/v1/namespaces/cksb-audit/secrets/ledger-db"],
        text=True, capture_output=True, timeout=30)
    if read.stdout.strip() != "200":
        raise SystemExit(f"could not record the audit-log read event: HTTP {read.stdout.strip()} {read.stderr[:200]}")
    log("recorded the CKS B audit-log Secret read as night-operator")

    log("CKS B starting state ready (17 exercises)")
    print("SEED_CKSB_OK")


if __name__ == "__main__":
    main()
    Path("/opt/k8s-learning-lab/active-lab").write_text("cksb\n")
