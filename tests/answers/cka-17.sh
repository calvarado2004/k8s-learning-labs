#!/usr/bin/env bash
# Reference answer: CKA 17 — Route traffic through the Gateway API
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: gateway.networking.k8s.io/v1
kind: Gateway
metadata: {name: edge, namespace: cka-gateway}
spec:
  gatewayClassName: nginx
  listeners:
  - name: http
    protocol: HTTP
    port: 80
    allowedRoutes:
      namespaces:
        from: Same
---
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata: {name: hello-route, namespace: cka-gateway}
spec:
  parentRefs:
  - name: edge
  hostnames: [hello.labs.local]
  rules:
  - matches:
    - path: {type: PathPrefix, value: /}
    backendRefs:
    - name: hello
      port: 80
EOF
kubectl get gateway,httproute -n cka-gateway
