#!/usr/bin/env bash
# Reference answer: CKSB 12 — Replace a hardcoded password with a Secret
set -Eeuo pipefail

kubectl -n cksb-credentials create secret generic payments-db --from-file=password=/opt/course/cksb/12/password.txt --dry-run=client -o yaml | kubectl apply -f -
kubectl -n cksb-credentials patch deployment payments-api --type=json -p='[{"op":"replace","path":"/spec/template/spec/containers/0/env","value":[{"name":"DB_PASSWORD","valueFrom":{"secretKeyRef":{"name":"payments-db","key":"password"}}}]}]'
kubectl -n cksb-credentials rollout status deployment/payments-api --timeout=120s
kubectl -n cksb-credentials exec deployment/payments-api -- printenv DB_PASSWORD
