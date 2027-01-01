#!/usr/bin/env bash
# Reference answer: CKADB 08 — Give the slow API a startup probe
set -Eeuo pipefail

kubectl patch deployment slow-api -n ckadb-observe --type=json -p='[{"op":"add","path":"/spec/template/spec/containers/0/startupProbe","value":{"httpGet":{"path":"/healthz","port":8080},"periodSeconds":2,"failureThreshold":12}},{"op":"add","path":"/spec/template/spec/containers/0/readinessProbe","value":{"httpGet":{"path":"/ready","port":8080},"periodSeconds":5}}]'
kubectl rollout status deployment/slow-api -n ckadb-observe --timeout=180s
