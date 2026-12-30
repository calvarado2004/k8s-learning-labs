#!/usr/bin/env bash
# Reference answer: CKS 14 — Harden an insecure workload manifest
set -Eeuo pipefail

cat > /opt/course/cks/14/safe-pod.yaml <<'EOF'
apiVersion: v1
kind: Pod
metadata: {name: safe-app, namespace: cks-hardening}
spec:
  securityContext:
    runAsNonRoot: true
    runAsUser: 20004
    seccompProfile: {type: RuntimeDefault}
  containers:
  - name: app
    image: busybox:1.36
    command: ["sleep", "3600"]
    securityContext:
      allowPrivilegeEscalation: false
      readOnlyRootFilesystem: true
      capabilities: {drop: [ALL]}
EOF
kubectl apply -f /opt/course/cks/14/safe-pod.yaml
kubectl wait --for=condition=Ready pod/safe-app -n cks-hardening --timeout=90s
