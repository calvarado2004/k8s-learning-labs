#!/usr/bin/env bash
# Reference answer: CKADB 12 — Apply team defaults with a LimitRange
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: LimitRange
metadata:
  name: team-defaults
  namespace: ckadb-config
spec:
  limits:
  - type: Container
    default:
      cpu: 300m
      memory: 128Mi
    defaultRequest:
      cpu: 100m
      memory: 64Mi
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: tiny-api
  namespace: ckadb-config
spec:
  replicas: 2
  selector:
    matchLabels: {app: tiny-api}
  template:
    metadata:
      labels: {app: tiny-api}
    spec:
      containers:
      - name: api
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
EOF
kubectl rollout status deployment/tiny-api -n ckadb-config --timeout=120s
