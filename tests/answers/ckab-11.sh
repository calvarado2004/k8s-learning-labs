#!/usr/bin/env bash
# Reference answer: CKAB 11 — Create the docs-site ConfigMap the Deployment needs
set -Eeuo pipefail

kubectl create configmap docs-site-config -n ckab-trouble --from-file=index.html=/course/ckab/11/index.html --dry-run=client -o yaml | kubectl apply -f -
kubectl rollout status deployment/docs-site -n ckab-trouble --timeout=120s
