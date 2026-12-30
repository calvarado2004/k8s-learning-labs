#!/usr/bin/env bash
# Reference answer: CKAD 03 — Add a checkout log sidecar
set -Eeuo pipefail

kubectl patch deployment checkout -n ckad-patterns --type=json -p='[{"op":"add","path":"/spec/template/spec/volumes","value":[{"name":"checkout-logs","emptyDir":{}}]},{"op":"add","path":"/spec/template/spec/containers/0/volumeMounts","value":[{"name":"checkout-logs","mountPath":"/var/log/checkout"}]},{"op":"add","path":"/spec/template/spec/containers/-","value":{"name":"log-tail","image":"busybox:1.36","command":["/bin/sh","-c","tail -F /var/log/checkout/access.log"],"volumeMounts":[{"name":"checkout-logs","mountPath":"/var/log/checkout"}]}}]'
kubectl rollout status deployment/checkout -n ckad-patterns
