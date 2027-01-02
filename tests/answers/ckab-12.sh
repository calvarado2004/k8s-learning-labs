#!/usr/bin/env bash
# Reference answer: CKAB 12 — Spread two replicas with pod anti-affinity
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: apps/v1
kind: Deployment
metadata: {name: spread-api, namespace: ckab-sched}
spec:
  replicas: 2
  selector: {matchLabels: {app: spread-api}}
  template:
    metadata: {labels: {app: spread-api}}
    spec:
      affinity:
        podAntiAffinity:
          requiredDuringSchedulingIgnoredDuringExecution:
          - labelSelector:
              matchLabels: {app: spread-api}
            topologyKey: kubernetes.io/hostname
      containers:
      - name: app
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
EOF
kubectl rollout status deployment/spread-api -n ckab-sched --timeout=120s
