#!/usr/bin/env python3
"""Seed the 17 original CKS exercises. Run as root via setup/cks-seed.sh --reset."""
from __future__ import annotations
import os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from seedlib import (create_namespaces, apply_yaml, cleanup_learning_state, kube,
                     log, make_writable, set_ingress_nodeports, wait_pod, wait_rollout, write_tree)

APPARMOR_PROFILE = Path('/etc/apparmor.d/meridian-readonly')


def main() -> None:
    cleanup_learning_state()
    create_namespaces({
        "cks-net": None, "cks-tls": None, "cks-rbac": None, "cks-accounts": None,
        "cks-hardening": None, "cks-psa": None, "cks-runtime": None,
        "cks-secrets": None,
        "cks-admission": {"admission": "enforce"},
    })
    write_tree("/lab/setup/cks-course", "/opt/course/cks")
    make_writable("/opt/course")
    set_ingress_nodeports(31080, 31443)
    log("applying CKS starting state")

    # 01 - metadata client, reachable before any policy is applied.
    apply_yaml('''apiVersion: v1
kind: Pod
metadata:
  name: metadata-client
  namespace: cks-net
  labels: {app: client}
spec:
  containers:
  - name: client
    image: busybox:1.36
    command: ["/bin/sh", "-c", "sleep 3600"]
''')
    wait_pod("metadata-client", "cks-net")

    # 02 - Service and Pods for TLS termination.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata: {name: hello, namespace: cks-tls}
spec:
  replicas: 2
  selector: {matchLabels: {app: hello}}
  template:
    metadata: {labels: {app: hello}}
    spec:
      containers:
      - name: web
        image: nginx:1.27-alpine
        ports: [{containerPort: 80}]
---
apiVersion: v1
kind: Service
metadata: {name: hello, namespace: cks-tls}
spec:
  selector: {app: hello}
  ports: [{name: http, port: 80, targetPort: 80}]
''')
    wait_rollout("hello", "cks-tls")

    # 05 - ServiceAccount to be bound to a narrow Role.
    apply_yaml('''apiVersion: v1
kind: ServiceAccount
metadata: {name: config-reporter, namespace: cks-rbac}
''')

    # 07 - deliberately dangerous anonymous cluster-admin binding.
    kube("create", "clusterrolebinding", "anonymous-superuser",
         "--clusterrole=cluster-admin", "--user=system:anonymous")

    # 12 - initial secret value for the rotation exercise.
    apply_yaml('''apiVersion: v1
kind: Secret
metadata: {name: merchant-key, namespace: cks-secrets}
type: Opaque
stringData:
  API_TOKEN: old-token-123
''')

    # 16 - make sure the local Falco rules file exists but has no active rule.
    rules = Path('/etc/falco/falco_rules.local.yaml')
    rules.parent.mkdir(parents=True, exist_ok=True)
    rules.write_text('# Local Falco rules for K8s Learning Labs\n')

    log("CKS starting state ready (17 exercises)")
    print("SEED_CKS_OK")


if __name__ == "__main__":
    main()
    Path("/opt/k8s-learning-lab/active-lab").write_text("cks\n")
