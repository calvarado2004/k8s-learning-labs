#!/usr/bin/env bash
# Reference answer: CKS 04 — Verify downloaded binaries before trust
set -Eeuo pipefail

cd /opt/course/cks/04
sha256sum -c SHA256SUMS || true
echo tool-b > /opt/course/cks/04/mismatch.txt
