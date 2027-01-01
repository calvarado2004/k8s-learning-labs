#!/usr/bin/env bash
# Reference answer: CKADB 03 — Run the three-completion batch import
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: batch/v1
kind: Job
metadata:
  name: batch-import
  namespace: ckadb-jobs
spec:
  completions: 3
  parallelism: 1
  backoffLimit: 2
  template:
    spec:
      restartPolicy: Never
      containers:
      - name: import
        image: busybox:1.36
        command: ["/bin/sh", "-c", "echo imported-batch"]
EOF
kubectl wait --for=condition=Complete job/batch-import -n ckadb-jobs --timeout=120s
