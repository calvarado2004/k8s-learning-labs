#!/usr/bin/env bash
# Reference answer: CKAD 13 — Harden the billing Pod identity
set -Eeuo pipefail

kubectl create serviceaccount billing-sa -n ckad-security
kubectl patch deployment billing-api -n ckad-security --type=merge -p '{"spec":{"template":{"spec":{"serviceAccountName":"billing-sa","automountServiceAccountToken":false,"securityContext":{"runAsNonRoot":true,"runAsUser":20001},"containers":[{"name":"api","image":"busybox:1.36","command":["/bin/sh","-c","sleep 3600"],"securityContext":{"readOnlyRootFilesystem":true,"allowPrivilegeEscalation":false,"capabilities":{"drop":["ALL"]},"seccompProfile":{"type":"RuntimeDefault"}}}]}}}}'
kubectl rollout status deployment/billing-api -n ckad-security
