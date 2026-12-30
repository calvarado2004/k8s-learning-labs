#!/usr/bin/env bash
# Reference answer: CKA 11 — Roll payments back to a known good release
set -Eeuo pipefail

kubectl rollout history deployment/payments-api -n cka-workloads
kubectl rollout undo deployment/payments-api -n cka-workloads --to-revision=1
kubectl rollout status deployment/payments-api -n cka-workloads --timeout=120s
