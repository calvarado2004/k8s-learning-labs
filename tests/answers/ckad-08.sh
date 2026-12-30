#!/usr/bin/env bash
# Reference answer: CKAD 08 — Install the ledger Helm chart
set -Eeuo pipefail

helm upgrade --install ledger /course/ckad/08/ledger -n ckad-helm --create-namespace --set replicaCount=2 --set image.tag=1.27-alpine --wait --timeout 2m
