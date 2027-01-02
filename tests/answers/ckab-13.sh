#!/usr/bin/env bash
# Reference answer: CKAB 13 — Taint worker-2 and tolerate it for the ingest Deployment
set -Eeuo pipefail

kubectl taint nodes labs-worker-2 dedicated=ingest:NoSchedule --overwrite
kubectl patch deployment ingest -n ckab-sched --type=json -p='[{"op":"add","path":"/spec/template/spec/tolerations","value":[{"key":"dedicated","operator":"Equal","value":"ingest","effect":"NoSchedule"}]},{"op":"add","path":"/spec/template/spec/nodeSelector","value":{"kubernetes.io/hostname":"labs-worker-2"}}]'
kubectl rollout status deployment/ingest -n ckab-sched --timeout=120s
