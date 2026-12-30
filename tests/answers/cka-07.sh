#!/usr/bin/env bash
# Reference answer: CKA 07 — Plan a highly available kubeadm control plane
set -Eeuo pipefail

cat > /course/cka/07/kubeadm-ha.yaml <<'EOF'
apiVersion: kubeadm.k8s.io/v1beta4
kind: ClusterConfiguration
kubernetesVersion: v1.37.4
controlPlaneEndpoint: api.labs.local:6443
networking:
  podSubnet: 10.244.0.0/16
  serviceSubnet: 10.96.0.0/12
EOF
kubectl version --client -o yaml | head
