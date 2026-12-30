#!/usr/bin/env bash
# Reference answer: CKA 13 — Pin a cache Pod to a fast node
set -Eeuo pipefail

kubectl label node labs-worker-1 tier=fast --overwrite
cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata: {name: fast-cache, namespace: cka-scheduling}
spec:
  containers:
  - name: cache
    image: busybox:1.36
    command: ["sh", "-c", "sleep 3600"]
  affinity:
    nodeAffinity:
      requiredDuringSchedulingIgnoredDuringExecution:
        nodeSelectorTerms:
        - matchExpressions:
          - key: tier
            operator: In
            values: [fast]
EOF
kubectl wait --for=condition=Ready pod/fast-cache -n cka-scheduling --timeout=90s
