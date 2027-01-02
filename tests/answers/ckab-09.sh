#!/usr/bin/env bash
# Reference answer: CKAB 09 — Repair the inventory Service selector
set -Eeuo pipefail

kubectl patch service inventory -n ckab-trouble --type=merge -p '{"spec":{"selector":{"app":"inventory"}}}'
kubectl get endpoints inventory -n ckab-trouble
kubectl exec deployment/client -n ckab-trouble -- wget -q -T 3 -O - http://inventory.ckab-trouble.svc.cluster.local/ | head -3
