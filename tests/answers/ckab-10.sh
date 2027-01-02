#!/usr/bin/env bash
# Reference answer: CKAB 10 — Right-size the report-jobs request to get it scheduled
set -Eeuo pipefail

kubectl patch deployment report-jobs -n ckab-trouble --type=json -p='[{"op":"replace","path":"/spec/template/spec/containers/0/resources/requests/cpu","value":"250m"}]'
kubectl rollout status deployment/report-jobs -n ckab-trouble --timeout=120s
