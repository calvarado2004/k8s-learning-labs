#!/usr/bin/env bash
# Reference answer: CKAB 03 — Bind a dashboard reader to the view ClusterRole
set -Eeuo pipefail

kubectl create rolebinding dashboard-reader-view -n ckab-arch --clusterrole=view --serviceaccount=ckab-arch:dashboard-reader
kubectl auth can-i list pods -n ckab-arch --as=system:serviceaccount:ckab-arch:dashboard-reader
kubectl auth can-i list pods -n kube-system --as=system:serviceaccount:ckab-arch:dashboard-reader || true
