#!/usr/bin/env bash
# Reference answer: CKADB 06 — Install the pulse chart with Helm overrides
set -Eeuo pipefail

helm upgrade --install pulse /course/ckadb/06/pulse -n ckadb-helm --create-namespace --set replicaCount=3 --set image.tag=1.31-alpine --wait --timeout 2m
kubectl rollout status deployment/pulse -n ckadb-helm --timeout=120s
