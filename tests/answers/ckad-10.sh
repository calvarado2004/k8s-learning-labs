#!/usr/bin/env bash
# Reference answer: CKAD 10 — Give edge-gateway health probes
set -Eeuo pipefail

kubectl patch deployment edge-gateway -n ckad-observe --type=json -p='[{"op":"add","path":"/spec/template/spec/containers/0/startupProbe","value":{"httpGet":{"path":"/healthz","port":80},"periodSeconds":2,"failureThreshold":20}},{"op":"add","path":"/spec/template/spec/containers/0/readinessProbe","value":{"httpGet":{"path":"/ready","port":80},"periodSeconds":5}},{"op":"add","path":"/spec/template/spec/containers/0/livenessProbe","value":{"httpGet":{"path":"/live","port":80},"periodSeconds":10}}]'
kubectl rollout status deployment/edge-gateway -n ckad-observe
