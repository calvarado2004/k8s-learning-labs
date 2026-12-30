#!/usr/bin/env bash
# Reference answer: CKA 04 — Install the audit-board Helm chart
set -Eeuo pipefail

helm upgrade --install audit-board /course/cka/04/audit-board -n cka-helm --create-namespace --set replicaCount=3 --set image.tag=1.27 --wait --timeout 2m
