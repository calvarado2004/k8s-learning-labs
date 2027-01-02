#!/usr/bin/env bash
# Reference answer: CKSB 16 — Detect container shells with a Falco rule
set -Eeuo pipefail

sudo tee -a /etc/falco/falco_rules.local.yaml >/dev/null <<'EOF'

- rule: Shell Spawned in Container
  desc: Detect an interactive shell launched inside a container
  condition: spawned_process and container and proc.name in (bash, sh, ash, dash)
  output: "Shell spawned in container (user=%user.name container=%container.name process=%proc.name parent=%proc.pname cmdline=%proc.cmdline)"
  priority: WARNING
  tags: [container, shell, mitre_execution]
EOF
