#!/usr/bin/env bash
# Reference answer: CKA 12 — Autoscale the render workers
set -Eeuo pipefail

kubectl autoscale deployment render-worker -n cka-workloads --name=render-hpa --min=2 --max=5 --cpu-percent=60 --dry-run=client -o yaml | kubectl apply -f -
