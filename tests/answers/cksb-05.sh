#!/usr/bin/env bash
# Reference answer: CKSB 05 — Read only one Secret by name
set -Eeuo pipefail

kubectl -n cksb-rbac patch role secret-reader --type=json -p='[{"op":"replace","path":"/rules","value":[{"apiGroups":[""],"resources":["secrets"],"resourceNames":["payments-db"],"verbs":["get"]}]}]'
kubectl -n cksb-rbac auth can-i get secret/payments-db --as=system:serviceaccount:cksb-rbac:billing-bot
kubectl -n cksb-rbac auth can-i get secret/payroll-db --as=system:serviceaccount:cksb-rbac:billing-bot || true
kubectl -n cksb-rbac auth can-i list secrets --as=system:serviceaccount:cksb-rbac:billing-bot || true
