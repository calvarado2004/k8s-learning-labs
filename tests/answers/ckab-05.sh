#!/usr/bin/env bash
# Reference answer: CKAB 05 — Mint a kubeadm join token and record the command
set -Eeuo pipefail

mkdir -p /course/ckab/05
kubeadm token create --print-join-command --ttl 30m > /course/ckab/05/join-command.txt
cat /course/ckab/05/join-command.txt
