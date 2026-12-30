#!/usr/bin/env bash
# Reference answer: CKA 05 — Apply the site-config overlay
set -Eeuo pipefail

kubectl create namespace cka-kustomize --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -k /course/cka/05/site-config
kubectl rollout status deployment/site-config -n cka-kustomize
