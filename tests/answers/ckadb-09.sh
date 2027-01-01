#!/usr/bin/env bash
# Reference answer: CKADB 09 — Diagnose the pricing worker crash
set -Eeuo pipefail

kubectl patch deployment pricing-worker -n ckadb-observe --type=json -p='[{"op":"replace","path":"/spec/template/spec/containers/0/command","value":["/bin/sh","-c","cat /etc/pricing/config.yaml && sleep 3600"]}]'
kubectl rollout status deployment/pricing-worker -n ckadb-observe --timeout=120s
