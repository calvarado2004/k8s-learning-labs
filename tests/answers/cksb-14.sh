#!/usr/bin/env bash
# Reference answer: CKSB 14 — Restrict images with a ValidatingAdmissionPolicy allowlist
set -Eeuo pipefail

cat <<'EOF' | kubectl apply -f -
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicy
metadata:
  name: trusted-repository
spec:
  failurePolicy: Fail
  matchConstraints:
    resourceRules:
    - apiGroups: [""]
      apiVersions: ["v1"]
      operations: ["CREATE", "UPDATE"]
      resources: ["pods"]
  validations:
  - expression: "object.spec.containers.all(c, c.image == 'busybox:1.36')"
    message: "only the approved image busybox:1.36 may be used"
---
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicyBinding
metadata:
  name: trusted-repository-binding
spec:
  policyName: trusted-repository
  validationActions: ["Deny"]
  matchResources:
    namespaceSelector:
      matchLabels:
        supplychain: enforce
EOF
