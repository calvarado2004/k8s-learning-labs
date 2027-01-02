#!/usr/bin/env bash
# Reference answer: CKSB 11 — Allow only same-namespace app traffic to a service
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: ledger-from-app
  namespace: cksb-micro
spec:
  podSelector:
    matchLabels:
      app: ledger
  policyTypes: ["Ingress"]
  ingress:
  - from:
    - podSelector:
        matchLabels:
          app: app
    ports:
    - protocol: TCP
      port: 80
EOF
kubectl -n cksb-micro exec deployment/app-client -- wget -q -T 3 -O - http://ledger.cksb-micro.svc.cluster.local/ | head -2
kubectl -n cksb-micro exec deployment/intruder -- wget -q -T 3 -O - http://ledger.cksb-micro.svc.cluster.local/ || echo "intruder blocked"
kubectl -n cksb-partner exec deployment/partner -- wget -q -T 3 -O - http://ledger.cksb-micro.svc.cluster.local/ || echo "partner blocked"
