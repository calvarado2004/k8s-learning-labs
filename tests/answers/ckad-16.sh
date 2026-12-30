#!/usr/bin/env bash
# Reference answer: CKAD 16 — Publish the cafe through Ingress
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: cafe
  namespace: ckad-net
spec:
  ingressClassName: nginx
  rules:
  - host: cafe.labs.local
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: cafe
            port:
              number: 80
EOF
