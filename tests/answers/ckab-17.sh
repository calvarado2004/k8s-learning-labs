#!/usr/bin/env bash
# Reference answer: CKAB 17 — Admit only a labelled namespace to the API Service
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: api-from-allowed, namespace: ckab-net}
spec:
  podSelector: {matchLabels: {app: api}}
  policyTypes: ["Ingress"]
  ingress:
  - from:
    - namespaceSelector:
        matchLabels: {access: allowed}
    ports:
    - protocol: TCP
      port: 80
EOF
kubectl exec deployment/allowed-client -n ckab-client -- wget -q -T 3 -O - http://api.ckab-net.svc.cluster.local/ | head -2
