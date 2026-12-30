#!/usr/bin/env bash
# Reference answer: CKA 10 — Configure delayed binding with a StorageClass
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata: {name: deferred-reports}
provisioner: kubernetes.io/no-provisioner
volumeBindingMode: WaitForFirstConsumer
reclaimPolicy: Retain
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {name: report-claim, namespace: cka-storage}
spec:
  accessModes: [ReadWriteOnce]
  storageClassName: deferred-reports
  resources: {requests: {storage: 500Mi}}
---
apiVersion: v1
kind: Pod
metadata: {name: report-reader, namespace: cka-storage}
spec:
  containers:
  - name: reader
    image: busybox:1.36
    command: ["sh", "-c", "sleep 3600"]
    volumeMounts: [{name: reports, mountPath: /reports}]
  volumes:
  - name: reports
    persistentVolumeClaim: {claimName: report-claim}
EOF
kubectl wait --for=jsonpath='{.status.phase}'=Bound pvc/report-claim -n cka-storage --timeout=120s
kubectl wait --for=condition=Ready pod/report-reader -n cka-storage --timeout=120s
