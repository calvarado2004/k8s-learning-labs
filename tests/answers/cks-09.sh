#!/usr/bin/env bash
# Reference answer: CKS 09 — Seal a Pod with seccomp and a read-only root
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata: {name: sealed-pod, namespace: cks-runtime}
spec:
  securityContext:
    runAsNonRoot: true
    runAsUser: 20002
    seccompProfile: {type: RuntimeDefault}
  containers:
  - name: app
    image: busybox:1.36
    command: ["sleep", "3600"]
    securityContext:
      allowPrivilegeEscalation: false
      readOnlyRootFilesystem: true
      seccompProfile: {type: RuntimeDefault}
      capabilities: {drop: [ALL]}
EOF
kubectl wait --for=condition=Ready pod/sealed-pod -n cks-runtime --timeout=90s
