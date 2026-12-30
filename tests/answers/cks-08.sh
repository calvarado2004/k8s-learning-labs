#!/usr/bin/env bash
# Reference answer: CKS 08 — Confine a Pod with AppArmor
set -Eeuo pipefail

sudo apparmor_parser -r /opt/course/cks/08/meridian-readonly
cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata: {name: apparmor-test, namespace: cks-hardening}
spec:
  nodeSelector: {kubernetes.io/hostname: labs-worker-1}
  containers:
  - name: app
    image: busybox:1.36
    command: ["sleep", "3600"]
    securityContext:
      appArmorProfile:
        type: Localhost
        localhostProfile: meridian-readonly
EOF
kubectl wait --for=condition=Ready pod/apparmor-test -n cks-hardening --timeout=90s
