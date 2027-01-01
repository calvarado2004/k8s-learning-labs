#!/usr/bin/env bash
# Reference answer: CKADB 15 — Repair the report Service
set -Eeuo pipefail

kubectl patch service report -n ckadb-net --type=merge -p '{"spec":{"selector":{"app":"report"},"ports":[{"name":"http","port":80,"targetPort":80}]}}'
kubectl get endpoints report -n ckadb-net
kubectl exec deployment/client -n ckadb-net -- wget -q -T 3 -O - http://report.ckadb-net.svc.cluster.local/ | head -3
