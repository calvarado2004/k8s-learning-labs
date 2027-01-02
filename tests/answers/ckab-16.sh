#!/usr/bin/env bash
# Reference answer: CKAB 16 — Expose edge-web on a NodePort
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: Service
metadata: {name: edge-web, namespace: ckab-net}
spec:
  type: NodePort
  selector: {app: edge-web}
  ports:
  - name: http
    port: 80
    targetPort: 80
    nodePort: 30123
EOF
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:30123/ || true
