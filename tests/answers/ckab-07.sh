#!/usr/bin/env bash
# Reference answer: CKAB 07 — Install the clock chart with Helm overrides
set -Eeuo pipefail

helm upgrade --install clock /course/ckab/07/clock -n ckab-helm --create-namespace --set replicaCount=2 --set image.tag=1.31-alpine --wait --timeout 2m
kubectl rollout status deployment/clock -n ckab-helm --timeout=120s
