#!/usr/bin/env bash
# Reference answer: CKADB 05 — Roll the payments release back
set -Eeuo pipefail

kubectl rollout undo deployment/payments -n ckadb-deploy --to-revision=1
kubectl rollout status deployment/payments -n ckadb-deploy --timeout=120s
