#!/usr/bin/env bash
# Reference answer: CKS 01 — Stop metadata egress on one port
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: cilium.io/v2
kind: CiliumNetworkPolicy
metadata:
  name: metadata-deny
  namespace: cks-net
spec:
  endpointSelector:
    matchLabels:
      app: client
  egress:
  - toCIDR: ["0.0.0.0/0"]
  - toEndpoints:
    - matchLabels:
        "k8s:io.kubernetes.pod.namespace": kube-system
    toPorts:
    - ports:
      - port: "53"
        protocol: UDP
      - port: "53"
        protocol: TCP
  egressDeny:
  - toCIDR: ["192.168.100.21/32"]
    toPorts:
    - ports:
      - port: "9055"
        protocol: TCP
EOF
