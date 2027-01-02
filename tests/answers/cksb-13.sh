#!/usr/bin/env bash
# Reference answer: CKSB 13 — Pin a Deployment image by digest
set -Eeuo pipefail

DIGEST=$(kubectl -n cksb-supply get pod -l app=source-app -o jsonpath='{.items[0].status.containerStatuses[0].imageID}' | sed 's#.*@##')
echo "$DIGEST"
cat <<EOF | kubectl apply -f -
apiVersion: apps/v1
kind: Deployment
metadata:
  name: pinned-app
  namespace: cksb-supply
spec:
  replicas: 1
  selector:
    matchLabels:
      app: pinned-app
  template:
    metadata:
      labels:
        app: pinned-app
    spec:
      containers:
      - name: app
        image: busybox:1.36@$DIGEST
        command: ["sh", "-c", "sleep 3600"]
EOF
kubectl -n cksb-supply rollout status deployment/pinned-app --timeout=180s
