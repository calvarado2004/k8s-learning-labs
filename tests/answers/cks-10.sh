#!/usr/bin/env bash
# Reference answer: CKS 10 — Enforce restricted Pod Security in a namespace
set -Eeuo pipefail

kubectl label namespace cks-psa pod-security.kubernetes.io/enforce=restricted pod-security.kubernetes.io/enforce-version=latest --overwrite
kubectl patch namespace cks-psa --type=merge -p '{"metadata":{"labels":{"pod-security.kubernetes.io/audit":"restricted","pod-security.kubernetes.io/warn":"restricted"}}}'
cat <<'EOF' | kubectl apply -f -
apiVersion: apps/v1
kind: Deployment
metadata: {name: restricted-app, namespace: cks-psa}
spec:
  replicas: 1
  selector: {matchLabels: {app: restricted-app}}
  template:
    metadata: {labels: {app: restricted-app}}
    spec:
      securityContext:
        runAsNonRoot: true
        runAsUser: 20003
        seccompProfile: {type: RuntimeDefault}
      containers:
      - name: app
        image: busybox:1.36
        command: ["sleep", "3600"]
        securityContext:
          allowPrivilegeEscalation: false
          readOnlyRootFilesystem: true
          capabilities: {drop: [ALL]}
EOF
kubectl rollout status deployment/restricted-app -n cks-psa
