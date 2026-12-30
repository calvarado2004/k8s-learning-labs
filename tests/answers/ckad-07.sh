#!/usr/bin/env bash
# Reference answer: CKAD 07 — Cut over to the green release
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: apps/v1
kind: Deployment
metadata:
  name: checkout-green
  namespace: ckad-deploy
spec:
  replicas: 2
  selector:
    matchLabels:
      app: checkout
      track: green
  template:
    metadata:
      labels:
        app: checkout
        track: green
    spec:
      containers:
      - name: web
        image: nginx:1.27
EOF
kubectl patch service checkout-svc -n ckad-deploy --type=merge -p '{"spec":{"selector":{"app":"checkout","track":"green"}}}'
kubectl rollout status deployment/checkout-green -n ckad-deploy --timeout=120s
