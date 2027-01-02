#!/usr/bin/env bash
# Reference answer: CKSB 01 — Lock down egress with a default-deny NetworkPolicy
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: egress-guard
  namespace: cksb-net
spec:
  podSelector: {}
  policyTypes: ["Egress"]
  egress:
  - to:
    - namespaceSelector:
        matchLabels:
          kubernetes.io/metadata.name: kube-system
    ports:
    - protocol: UDP
      port: 53
    - protocol: TCP
      port: 53
  - to:
    - podSelector:
        matchLabels:
          app: api
    ports:
    - protocol: TCP
      port: 80
EOF
kubectl -n cksb-net exec deployment/client -- nslookup api.cksb-net.svc.cluster.local
kubectl -n cksb-net exec deployment/client -- wget -q -T 3 -O - http://api.cksb-net.svc.cluster.local/ | head -2
kubectl -n cksb-net exec deployment/client -- wget -q -T 3 -O - http://blocked.cksb-other.svc.cluster.local/ || echo "blocked as intended"
