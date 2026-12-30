#!/usr/bin/env bash
# Reference answer: CKS 03 — Capture a CIS kube-bench report
set -Eeuo pipefail

sudo mkdir -p /opt/course/cks/03 && sudo chmod 777 /opt/course/cks/03
sudo kube-bench run --json > /opt/course/cks/03/kube-bench.json
python3 - <<'EOF'
import json
r=json.load(open('/opt/course/cks/03/kube-bench.json'))
print(r.get('Summary'))
EOF
