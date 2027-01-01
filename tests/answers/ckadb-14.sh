#!/usr/bin/env bash
# Reference answer: CKADB 14 — Give the token client its Secret
set -Eeuo pipefail

kubectl create secret generic api-token -n ckadb-security --from-file=token=/course/ckadb/14/token.txt --dry-run=client -o yaml | kubectl apply -f -
kubectl patch deployment token-client -n ckadb-security --type=json -p='[{"op":"add","path":"/spec/template/spec/containers/0/env","value":[{"name":"API_TOKEN","valueFrom":{"secretKeyRef":{"name":"api-token","key":"token"}}}]},{"op":"add","path":"/spec/template/spec/volumes","value":[{"name":"apitoken","secret":{"secretName":"api-token","defaultMode":256}}]},{"op":"add","path":"/spec/template/spec/containers/0/volumeMounts","value":[{"name":"apitoken","mountPath":"/etc/apitoken","readOnly":true}]}]'
kubectl rollout status deployment/token-client -n ckadb-security --timeout=120s
