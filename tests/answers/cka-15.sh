#!/usr/bin/env bash
# Reference answer: CKA 15 — Repair payment service discovery
set -Eeuo pipefail

kubectl patch service payments-api -n cka-troubleshoot --type=merge -p '{"spec":{"selector":{"app":"payments-api","tier":"api"},"ports":[{"name":"http","port":80,"protocol":"TCP","targetPort":80}]}}'
kubectl get endpointslice -n cka-troubleshoot -l kubernetes.io/service-name=payments-api
kubectl exec netcheck -n cka-troubleshoot -- wget -q -T3 -O- http://payments-api.cka-troubleshoot.svc.cluster.local
