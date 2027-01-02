#!/usr/bin/env bash
# Reference answer: CKSB 07 — Apply a localhost seccomp profile
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata:
  name: seccomp-sandbox
  namespace: cksb-hardening
spec:
  nodeSelector:
    kubernetes.io/hostname: labs-worker-1
  securityContext:
    seccompProfile:
      type: Localhost
      localhostProfile: profiles/no-chmod.json
  containers:
  - name: app
    image: busybox:1.36
    command: ["sh", "-c", "sleep 3600"]
EOF
kubectl wait --for=condition=Ready pod/seccomp-sandbox -n cksb-hardening --timeout=120s
kubectl -n cksb-hardening exec seccomp-sandbox -- sh -c 'touch /tmp/x && chmod 600 /tmp/x' || true
