#!/usr/bin/env bash
# Reference answer: CKA 01 — Delegate Pod inventory to a ServiceAccount
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata: {name: pod-inventory, namespace: cka-access}
rules:
- apiGroups: [""]
  resources: [pods]
  verbs: [get, list, watch]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata: {name: inventory-bot-binding, namespace: cka-access}
subjects:
- kind: ServiceAccount
  name: inventory-bot
  namespace: cka-access
roleRef:
  kind: Role
  name: pod-inventory
  apiGroup: rbac.authorization.k8s.io
EOF
kubectl auth can-i list pods -n cka-access --as=system:serviceaccount:cka-access:inventory-bot
