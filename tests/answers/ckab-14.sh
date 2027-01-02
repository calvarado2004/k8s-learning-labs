#!/usr/bin/env bash
# Reference answer: CKAB 14 — Give the critical batch a PriorityClass
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: scheduling.k8s.io/v1
kind: PriorityClass
metadata: {name: critical-batch}
value: 100000
preemptionPolicy: Never
globalDefault: false
description: "CKAD CKA B critical batch work"
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: batch-critical, namespace: ckab-sched}
spec:
  replicas: 1
  selector: {matchLabels: {app: batch-critical}}
  template:
    metadata: {labels: {app: batch-critical}}
    spec:
      priorityClassName: critical-batch
      containers:
      - name: worker
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
EOF
kubectl rollout status deployment/batch-critical -n ckab-sched --timeout=120s
