#!/usr/bin/env bash
# Reference answer: CKA 06 — Install a governance custom resource
set -Eeuo pipefail

kubectl apply -f /course/cka/06/compliance-crd.yaml
kubectl wait --for=condition=Established crd/compliancechecks.governance.labs --timeout=60s
cat <<'EOF' | kubectl apply -f -
apiVersion: governance.labs/v1
kind: ComplianceCheck
metadata:
  name: monthly-review
  namespace: cka-governance
spec:
  interval: monthly
  owner: platform-team
EOF
