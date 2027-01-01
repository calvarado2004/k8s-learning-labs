#!/usr/bin/env bash
# Reference answer: CKADB 17 — Split the portal with path-based Ingress
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: portal
  namespace: ckadb-net
  annotations:
    nginx.ingress.kubernetes.io/rewrite-target: /
spec:
  ingressClassName: nginx
  rules:
  - host: portal.labs.local
    http:
      paths:
      - path: /support
        pathType: Prefix
        backend:
          service:
            name: support
            port:
              number: 80
      - path: /
        pathType: Prefix
        backend:
          service:
            name: shop
            port:
              number: 80
EOF
curl -s -H 'Host: portal.labs.local' http://127.0.0.1:30080/ | head -2
