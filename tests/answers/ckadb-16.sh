#!/usr/bin/env bash
# Reference answer: CKADB 16 — Lock down outbound traffic with an egress policy
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: strict-egress
  namespace: ckadb-net
spec:
  podSelector:
    matchLabels: {app: strict-client}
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
        matchLabels: {app: report}
    ports:
    - protocol: TCP
      port: 80
EOF
kubectl exec deployment/strict-client -n ckadb-net -- nslookup report.ckadb-net.svc.cluster.local
