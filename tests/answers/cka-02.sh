#!/usr/bin/env bash
# Reference answer: CKA 02 — Give a group read-only node visibility
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRole
metadata: {name: node-inventory}
rules:
- apiGroups: [""]
  resources: [nodes]
  verbs: [get, list, watch]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRoleBinding
metadata: {name: platform-node-viewers}
subjects:
- kind: Group
  name: platform:viewers
  apiGroup: rbac.authorization.k8s.io
roleRef:
  kind: ClusterRole
  name: node-inventory
  apiGroup: rbac.authorization.k8s.io
EOF
kubectl auth can-i list nodes --as=platform-user --as-group=platform:viewers
