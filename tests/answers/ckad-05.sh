#!/usr/bin/env bash
# Reference answer: CKAD 05 — Bind a claim to a static volume
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: media-claim
  namespace: ckad-storage
spec:
  accessModes: [ReadWriteOnce]
  storageClassName: ""
  resources:
    requests:
      storage: 500Mi
---
apiVersion: v1
kind: Pod
metadata:
  name: album-reader
  namespace: ckad-storage
spec:
  containers:
  - name: reader
    image: busybox:1.36
    command: ["sh", "-c", "sleep 3600"]
    volumeMounts:
    - name: media
      mountPath: /mnt/media
  volumes:
  - name: media
    persistentVolumeClaim:
      claimName: media-claim
EOF
kubectl wait --for=jsonpath='{.status.phase}'=Bound pvc/media-claim -n ckad-storage --timeout=60s
kubectl wait --for=condition=Ready pod/album-reader -n ckad-storage --timeout=120s
