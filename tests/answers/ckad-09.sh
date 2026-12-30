#!/usr/bin/env bash
# Reference answer: CKAD 09 — Repair and apply a Kustomize overlay
set -Eeuo pipefail

python3 - <<'EOF'
from pathlib import Path
p=Path('/course/ckad/09/base/deployment.yaml')
s=p.read_text()
s=s.replace('apiVersion: apps/v1beta1','apiVersion: apps/v1')
s=s.replace('  replicas: 1\n','  replicas: 1\n  selector:\n    matchLabels:\n      app: pulse-api\n')
p.write_text(s)
EOF
kubectl apply -k /course/ckad/09/overlay
kubectl rollout status deployment/pulse-api -n ckad-kustomize
