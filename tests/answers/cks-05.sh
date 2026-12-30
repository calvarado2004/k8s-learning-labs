#!/usr/bin/env bash
# Reference answer: CKS 05 — Scope a reporter to ConfigMaps only
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata: {name: config-observer, namespace: cks-rbac}
rules:
- apiGroups: [""]
  resources: [configmaps]
  verbs: [get, list]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata: {name: config-observer-binding, namespace: cks-rbac}
subjects:
- kind: ServiceAccount
  name: config-reporter
  namespace: cks-rbac
roleRef:
  kind: Role
  name: config-observer
  apiGroup: rbac.authorization.k8s.io
EOF
