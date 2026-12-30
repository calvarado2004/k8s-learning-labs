#!/usr/bin/env bash
# Reference answer: CKAD 12 — Configure Storefront from ConfigMap and Secret
set -Eeuo pipefail

kubectl create secret generic storefront-secret -n ckad-config --from-file=DISCOUNT_CODE=/course/ckad/12/discount.txt --dry-run=client -o yaml | kubectl apply -f -
kubectl patch deployment storefront-api -n ckad-config --type=json -p='[{"op":"add","path":"/spec/template/spec/volumes","value":[{"name":"storefront-settings","configMap":{"name":"storefront-settings"}}]},{"op":"add","path":"/spec/template/spec/containers/0/env","value":[{"name":"CURRENCY","valueFrom":{"configMapKeyRef":{"name":"storefront-settings","key":"CURRENCY"}}},{"name":"DISCOUNT_CODE","valueFrom":{"secretKeyRef":{"name":"storefront-secret","key":"DISCOUNT_CODE"}}}]},{"op":"add","path":"/spec/template/spec/containers/0/volumeMounts","value":[{"name":"storefront-settings","mountPath":"/etc/storefront-settings","readOnly":true}]}]'
kubectl rollout status deployment/storefront-api -n ckad-config
