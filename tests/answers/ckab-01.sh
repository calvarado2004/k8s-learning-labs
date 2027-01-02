#!/usr/bin/env bash
# Reference answer: CKAB 01 — Pin a node-local archive volume to one worker
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: PersistentVolume
metadata:
  name: job-archive
spec:
  capacity: {storage: 2Gi}
  accessModes: [ReadWriteOnce]
  persistentVolumeReclaimPolicy: Retain
  storageClassName: archive
  local: {path: /srv/ckab-archive}
  nodeAffinity:
    required:
      nodeSelectorTerms:
      - matchExpressions:
        - key: kubernetes.io/hostname
          operator: In
          values: [labs-worker-1]
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {name: job-archive-claim, namespace: ckab-storage}
spec:
  accessModes: [ReadWriteOnce]
  storageClassName: archive
  resources: {requests: {storage: 1Gi}}
---
apiVersion: v1
kind: Pod
metadata: {name: archive-writer, namespace: ckab-storage}
spec:
  containers:
  - name: writer
    image: busybox:1.36
    command: ["sh", "-c", "sleep 3600"]
    volumeMounts: [{name: archive, mountPath: /archive}]
  volumes:
  - name: archive
    persistentVolumeClaim: {claimName: job-archive-claim}
EOF
kubectl wait --for=jsonpath='{.status.phase}'=Bound pvc/job-archive-claim -n ckab-storage --timeout=60s
kubectl wait --for=condition=Ready pod/archive-writer -n ckab-storage --timeout=120s
