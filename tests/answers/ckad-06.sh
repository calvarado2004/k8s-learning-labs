#!/usr/bin/env bash
# Reference answer: CKAD 06 — Roll the catalog forward safely
set -Eeuo pipefail

kubectl patch deployment catalog -n ckad-deploy --type=merge -p '{"spec":{"strategy":{"type":"RollingUpdate","rollingUpdate":{"maxSurge":1,"maxUnavailable":0}}}}'
kubectl set image deployment/catalog web=nginx:1.27 -n ckad-deploy
kubectl rollout status deployment/catalog -n ckad-deploy --timeout=120s
