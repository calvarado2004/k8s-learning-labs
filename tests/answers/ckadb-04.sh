#!/usr/bin/env bash
# Reference answer: CKADB 04 — Give the reader a memory-backed scratch volume
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata:
  name: proof-reader
  namespace: ckadb-patterns
spec:
  volumes:
  - name: scratch
    emptyDir:
      medium: Memory
      sizeLimit: 64Mi
  containers:
  - name: reader
    image: busybox:1.36
    command: ["/bin/sh", "-c", "echo draft > /scratch/note.txt; sleep 3600"]
    volumeMounts:
    - name: scratch
      mountPath: /scratch
EOF
kubectl wait --for=condition=Ready pod/proof-reader -n ckadb-patterns --timeout=90s
