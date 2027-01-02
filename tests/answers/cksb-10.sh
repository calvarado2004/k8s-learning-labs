#!/usr/bin/env bash
# Reference answer: CKSB 10 — Project a ServiceAccount token with an audience
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: apps/v1
kind: Deployment
metadata:
  name: vault-client
  namespace: cksb-tokens
spec:
  replicas: 1
  selector:
    matchLabels:
      app: vault-client
  template:
    metadata:
      labels:
        app: vault-client
    spec:
      serviceAccountName: vault-reader
      automountServiceAccountToken: false
      containers:
      - name: client
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
        volumeMounts:
        - name: vault-token
          mountPath: /var/run/secrets/tokens
          readOnly: true
      volumes:
      - name: vault-token
        projected:
          sources:
          - serviceAccountToken:
              audience: vault.labs.local
              expirationSeconds: 600
              path: vault-token
EOF
kubectl -n cksb-tokens rollout status deployment/vault-client --timeout=120s
kubectl -n cksb-tokens exec deployment/vault-client -- sh -c 'cat /var/run/secrets/tokens/vault-token; echo; ls -l /var/run/secrets/kubernetes.io/serviceaccount 2>&1 || true'
