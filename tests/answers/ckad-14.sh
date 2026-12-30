#!/usr/bin/env bash
# Reference answer: CKAD 14 — Budget a reporting Deployment
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: ResourceQuota
metadata: {name: team-budget, namespace: ckad-scale}
spec:
  hard:
    pods: "6"
    requests.cpu: "1"
    requests.memory: 512Mi
    limits.cpu: "3"
    limits.memory: 1Gi
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: report-api, namespace: ckad-scale}
spec:
  replicas: 2
  selector: {matchLabels: {app: report-api}}
  template:
    metadata: {labels: {app: report-api}}
    spec:
      containers:
      - name: api
        image: busybox:1.36
        command: ["/bin/sh", "-c", "sleep 3600"]
        resources:
          requests: {cpu: 100m, memory: 64Mi}
          limits: {cpu: 300m, memory: 128Mi}
EOF
kubectl rollout status deployment/report-api -n ckad-scale
