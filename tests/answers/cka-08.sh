#!/usr/bin/env bash
# Reference answer: CKA 08 — Report control-plane certificate expiry
set -Eeuo pipefail

sudo mkdir -p /course/cka/08 && sudo chmod 777 /course/cka/08
sudo kubeadm certs check-expiration > /course/cka/08/certificates.txt
head -12 /course/cka/08/certificates.txt
