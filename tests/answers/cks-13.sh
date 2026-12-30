#!/usr/bin/env bash
# Reference answer: CKS 13 — Scan a container image with Trivy
set -Eeuo pipefail

sudo mkdir -p /opt/course/cks/13 && sudo chmod 777 /opt/course/cks/13
sudo trivy image --format json --output /opt/course/cks/13/trivy.json nginx:1.27-alpine
python3 -c 'import json; d=json.load(open("/opt/course/cks/13/trivy.json")); print(d.get("ArtifactName"), len(d.get("Results",[])))'
