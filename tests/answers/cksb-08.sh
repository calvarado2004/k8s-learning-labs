#!/usr/bin/env bash
# Reference answer: CKSB 08 — Block hostPath Pods with baseline Pod Security
set -Eeuo pipefail

kubectl label namespace cksb-psa pod-security.kubernetes.io/enforce=baseline pod-security.kubernetes.io/enforce-version=latest --overwrite
cat <<'EOF' | kubectl apply -f -
apiVersion: apps/v1
kind: Deployment
metadata:
  name: baseline-app
  namespace: cksb-psa
spec:
  replicas: 1
  selector:
    matchLabels:
      app: baseline-app
  template:
    metadata:
      labels:
        app: baseline-app
    spec:
      containers:
      - name: app
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
EOF
kubectl -n cksb-psa rollout status deployment/baseline-app --timeout=120s
