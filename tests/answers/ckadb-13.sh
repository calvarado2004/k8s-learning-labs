#!/usr/bin/env bash
# Reference answer: CKADB 13 — Let a ServiceAccount read Pods
set -Eeuo pipefail

kubectl create serviceaccount pod-reader -n ckadb-security
cat <<'EOF' | kubectl apply -f -
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: pod-reader-role
  namespace: ckadb-security
rules:
- apiGroups: [""]
  resources: ["pods"]
  verbs: ["get", "list", "watch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: pod-reader-binding
  namespace: ckadb-security
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: Role
  name: pod-reader-role
subjects:
- kind: ServiceAccount
  name: pod-reader
  namespace: ckadb-security
EOF
kubectl auth can-i list pods -n ckadb-security --as=system:serviceaccount:ckadb-security:pod-reader
