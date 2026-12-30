#!/usr/bin/env bash
# Reference answer: CKAD 04 — Generate a report with an initContainer
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata:
  name: report-builder
  namespace: ckad-patterns
spec:
  volumes:
  - name: work
    emptyDir: {}
  initContainers:
  - name: seed
    image: busybox:1.36
    command: ["/bin/sh", "-c", "echo -n ready-to-build > /work/report.txt"]
    volumeMounts:
    - {name: work, mountPath: /work}
  containers:
  - name: report
    image: busybox:1.36
    command: ["/bin/sh", "-c", "cat /work/report.txt; sleep 3600"]
    volumeMounts:
    - {name: work, mountPath: /work}
EOF
kubectl wait --for=condition=Ready pod/report-builder -n ckad-patterns --timeout=90s
