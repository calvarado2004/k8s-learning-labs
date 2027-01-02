#!/usr/bin/env bash
# Reference answer: CKAB 02 — Repair the legacy claim that cannot bind
set -Eeuo pipefail

kubectl delete pvc legacy-claim -n ckab-storage
cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {name: legacy-claim, namespace: ckab-storage}
spec:
  accessModes: [ReadWriteOnce]
  storageClassName: legacy
  volumeName: legacy-store
  resources: {requests: {storage: 1Gi}}
EOF
kubectl rollout status deployment/legacy-app -n ckab-storage --timeout=120s
