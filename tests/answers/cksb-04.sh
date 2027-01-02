#!/usr/bin/env bash
# Reference answer: CKSB 04 — Scope a cluster-wide pod-deleter binding to one namespace
set -Eeuo pipefail

kubectl delete clusterrolebinding deploy-bot-pods --ignore-not-found
kubectl -n cksb-deploy create rolebinding deploy-bot-pods --clusterrole=pod-deleter --serviceaccount=cksb-rbac:deploy-bot
kubectl auth can-i delete pods -n cksb-deploy --as=system:serviceaccount:cksb-rbac:deploy-bot
kubectl auth can-i delete pods -n cksb-rbac --as=system:serviceaccount:cksb-rbac:deploy-bot || true
