#!/usr/bin/env bash
# Reference answer: CKADB 07 — Finish the cyan Kustomize overlay
set -Eeuo pipefail

cat > /course/ckadb/07/overlay/kustomization.yaml <<'EOF'
resources:
- ../base
namespace: ckadb-deploy
namePrefix: cyan-
replicas:
- name: web
  count: 2
images:
- name: nginx
  newTag: "1.31-alpine"
commonLabels:
  tier: cyan
EOF
kubectl apply -k /course/ckadb/07/overlay
kubectl rollout status deployment/cyan-web -n ckadb-deploy --timeout=120s
