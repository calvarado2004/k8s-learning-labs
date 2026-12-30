#!/usr/bin/env bash
# Reference answer: CKA 14 — Repair checkout-worker from its logs
set -Eeuo pipefail

kubectl create configmap checkout-config -n cka-troubleshoot --from-file=config.json=/course/cka/14/config.json
kubectl patch deployment checkout-worker -n cka-troubleshoot --type=json -p='[{"op":"add","path":"/spec/template/spec/volumes","value":[{"name":"checkout-config","configMap":{"name":"checkout-config"}}]},{"op":"add","path":"/spec/template/spec/containers/0/volumeMounts","value":[{"name":"checkout-config","mountPath":"/etc/checkout","readOnly":true}]}]'
kubectl rollout status deployment/checkout-worker -n cka-troubleshoot --timeout=120s
