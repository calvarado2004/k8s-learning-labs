#!/usr/bin/env bash
# Reference answer: CKS 06 — Stop auto-mounting service-account tokens
set -Eeuo pipefail

kubectl patch serviceaccount default -n cks-accounts -p '{"automountServiceAccountToken":false}'
cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: ServiceAccount
metadata: {name: ci-runner, namespace: cks-accounts}
automountServiceAccountToken: false
EOF
