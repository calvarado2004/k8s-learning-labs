#!/usr/bin/env bash
# Reference answer: CKA 16 — Restrict the database to API traffic
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: database-allow-api, namespace: cka-net}
spec:
  podSelector:
    matchLabels: {app: database}
  policyTypes: [Ingress]
  ingress:
  - from:
    - podSelector: {matchLabels: {app: api}}
    ports:
    - protocol: TCP
      port: 80
EOF
