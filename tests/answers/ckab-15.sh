#!/usr/bin/env bash
# Reference answer: CKAB 15 — Add a custom hosts entry to CoreDNS
set -Eeuo pipefail

kubectl -n kube-system get configmap coredns -o json > /tmp/coredns.json
python3 - <<'PY'
import json
p='/tmp/coredns.json'; d=json.load(open(p)); c=d['data']['Corefile']
if 'legacy.internal' not in c:
    c=c.replace('hosts {', 'hosts {\n            10.20.30.40 legacy.internal', 1)
d['data']['Corefile']=c
json.dump(d, open(p,'w'))
PY
kubectl apply -f /tmp/coredns.json
kubectl -n kube-system rollout restart deployment/coredns
kubectl -n kube-system rollout status deployment/coredns --timeout=120s
kubectl exec deployment/client -n ckab-trouble -- nslookup legacy.internal || true
