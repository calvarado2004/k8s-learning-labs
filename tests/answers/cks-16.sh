#!/usr/bin/env bash
# Reference answer: CKS 16 — Write a Falco rule for shadow-file writes
set -Eeuo pipefail

sudo tee -a /etc/falco/falco_rules.local.yaml >/dev/null <<'EOF'
- rule: Write Shadow File
  desc: Detect write attempts to /etc/shadow
  condition: evt.is_open_write=true and fd.name=/etc/shadow
  output: "Shadow file write (user=%user.name file=%fd.name command=%proc.cmdline)"
  priority: CRITICAL
  tags: [filesystem, mitre_credential_access]
EOF
sudo falco --validate /etc/falco/falco_rules.local.yaml
