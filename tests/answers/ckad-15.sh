#!/usr/bin/env bash
# Reference answer: CKAD 15 — Use a custom resource
set -Eeuo pipefail

kubectl apply -f /course/ckad/15/widget-crd.yaml
kubectl wait --for=condition=Established crd/widgets.learning.labs --timeout=60s
cat <<'EOF' | kubectl apply -f -
apiVersion: learning.labs/v1
kind: Widget
metadata:
  name: signup-widget
  namespace: ckad-extend
spec:
  size: 3
  colour: gold
EOF
