#!/usr/bin/env bash
# Reference answer: CKA 09 — Mount a persistent library volume
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {name: library-claim, namespace: cka-storage}
spec:
  accessModes: [ReadWriteOnce]
  storageClassName: ""
  resources: {requests: {storage: 500Mi}}
---
apiVersion: v1
kind: Pod
metadata: {name: catalog-reader, namespace: cka-storage}
spec:
  containers:
  - name: reader
    image: busybox:1.36
    command: ["sh", "-c", "sleep 3600"]
    volumeMounts: [{name: library, mountPath: /library}]
  volumes:
  - name: library
    persistentVolumeClaim: {claimName: library-claim}
EOF
kubectl wait --for=jsonpath='{.status.phase}'=Bound pvc/library-claim -n cka-storage --timeout=60s
kubectl wait --for=condition=Ready pod/catalog-reader -n cka-storage --timeout=120s
