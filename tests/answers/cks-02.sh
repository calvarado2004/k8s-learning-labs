#!/usr/bin/env bash
# Reference answer: CKS 02 — Terminate TLS at the Ingress
set -Eeuo pipefail

kubectl create secret tls hello-tls -n cks-tls --cert=/opt/course/cks/02/tls.crt --key=/opt/course/cks/02/tls.key
cat <<'EOF' | kubectl apply -f -
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: hello
  namespace: cks-tls
spec:
  ingressClassName: nginx
  tls:
  - hosts: [secure.labs.local]
    secretName: hello-tls
  rules:
  - host: secure.labs.local
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: hello
            port:
              number: 80
EOF
curl -sk --resolve secure.labs.local:31443:127.0.0.1 https://secure.labs.local:31443/
