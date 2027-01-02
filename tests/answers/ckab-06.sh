#!/usr/bin/env bash
# Reference answer: CKAB 06 — Turn on kubelet client certificate rotation
set -Eeuo pipefail

sudo sed -i 's/rotateCertificates: false/rotateCertificates: true/' /var/lib/kubelet/config.yaml
sudo systemctl restart kubelet
kubectl get node labs-control
