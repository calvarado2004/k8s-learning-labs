#!/usr/bin/env bash
# Reference answer: CKADB 02 — Collect on every node with a DaemonSet
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: apps/v1
kind: DaemonSet
metadata:
  name: node-collector
  namespace: ckadb-patterns
spec:
  selector:
    matchLabels: {app: node-collector}
  template:
    metadata:
      labels: {app: node-collector}
    spec:
      tolerations:
      - key: node-role.kubernetes.io/control-plane
        operator: Exists
        effect: NoSchedule
      containers:
      - name: collector
        image: busybox:1.36
        command: ["/bin/sh", "-c", "while true; do echo collecting; sleep 30; done"]
EOF
kubectl rollout status daemonset/node-collector -n ckadb-patterns --timeout=120s
