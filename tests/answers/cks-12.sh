#!/usr/bin/env bash
# Reference answer: CKS 12 — Rotate a Secret and make it immutable
set -Eeuo pipefail

token=$(tr -d '\n' < /opt/course/cks/12/new-token.txt)
kubectl patch secret merchant-key -n cks-secrets --type=merge -p "$(python3 -c 'import json,sys,base64; print(json.dumps({"stringData":{"API_TOKEN":sys.argv[1]}}))' "$token")"
kubectl patch secret merchant-key -n cks-secrets --type=merge -p '{"immutable":true}'
cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata: {name: token-client, namespace: cks-secrets}
spec:
  containers:
  - name: app
    image: busybox:1.36
    command: ["sleep", "3600"]
    env:
    - name: API_TOKEN
      valueFrom: {secretKeyRef: {name: merchant-key, key: API_TOKEN}}
EOF
kubectl wait --for=condition=Ready pod/token-client -n cks-secrets --timeout=90s
