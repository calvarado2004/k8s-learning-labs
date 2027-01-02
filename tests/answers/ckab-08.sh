#!/usr/bin/env bash
# Reference answer: CKAB 08 — Repair the ledger Deployment's ConfigMap key
set -Eeuo pipefail

kubectl patch deployment ledger-api -n ckab-trouble --type=json -p='[{"op":"replace","path":"/spec/template/spec/containers/0/env/0/valueFrom/configMapKeyRef/key","value":"LEDGER_DSN"}]'
kubectl rollout status deployment/ledger-api -n ckab-trouble --timeout=120s
