#!/usr/bin/env bash
# Reference answer: CKS 07 — Remove anonymous cluster-admin access
set -Eeuo pipefail

kubectl get clusterrolebinding -o json | python3 -c 'import json,sys; d=json.load(sys.stdin); [print(x["metadata"]["name"]) for x in d["items"] if any(s.get("name")=="system:anonymous" for s in x.get("subjects",[]))]'
kubectl delete clusterrolebinding anonymous-superuser
kubectl auth can-i get secrets --as=system:anonymous || true
