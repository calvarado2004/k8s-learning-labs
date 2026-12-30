#!/usr/bin/env bash
# Reference answer: CKS 11 — Run a Pod under the gVisor runtime
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: node.k8s.io/v1
kind: RuntimeClass
metadata: {name: gvisor}
handler: runsc
---
apiVersion: v1
kind: Pod
metadata: {name: sandboxed-test, namespace: cks-runtime}
spec:
  nodeSelector: {kubernetes.io/hostname: labs-worker-1}
  runtimeClassName: gvisor
  containers:
  - name: app
    image: busybox:1.36
    command: ["sleep", "3600"]
EOF
kubectl wait --for=condition=Ready pod/sandboxed-test -n cks-runtime --timeout=120s
