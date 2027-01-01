#!/usr/bin/env bash
# Reference answer: CKADB 11 — Load the notifier settings with envFrom
set -Eeuo pipefail

kubectl create configmap notifier-settings -n ckadb-config --from-env-file=/course/ckadb/11/settings.env --dry-run=client -o yaml | kubectl apply -f -
kubectl patch deployment notifier -n ckadb-config --type=json -p='[{"op":"add","path":"/spec/template/spec/containers/0/envFrom","value":[{"configMapRef":{"name":"notifier-settings"}},{"secretRef":{"name":"notifier-credentials"}}]}]'
kubectl rollout status deployment/notifier -n ckadb-config --timeout=120s
