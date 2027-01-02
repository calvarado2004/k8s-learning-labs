#!/usr/bin/env bash
# Reference answer: CKSB 06 — Give a read-only Deployment a writable log volume
set -Eeuo pipefail

kubectl -n cksb-hardening patch deployment journal-writer --type=json -p='[{"op":"add","path":"/spec/template/spec/volumes","value":[{"name":"journal","emptyDir":{}}]},{"op":"add","path":"/spec/template/spec/containers/0/volumeMounts","value":[{"name":"journal","mountPath":"/var/log/journal"}]}]'
kubectl -n cksb-hardening rollout status deployment/journal-writer --timeout=180s
kubectl -n cksb-hardening exec deployment/journal-writer -- tail -n 1 /var/log/journal/run.log
