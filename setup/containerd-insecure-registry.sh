#!/usr/bin/env bash
# Let containerd pull from the VM's local HTTP registry (registry.labs.local:5000).
set -Eeuo pipefail
REG=registry.labs.local:5000
DIR="/etc/containerd/certs.d/$REG"
install -d "$DIR"
cat > "$DIR/hosts.toml" <<'TOML'
server = "http://registry.labs.local:5000"
[host."http://registry.labs.local:5000"]
  capabilities = ["pull", "resolve", "push"]
TOML
sed -i -E "0,/^[[:space:]]*config_path[[:space:]]*=/s|^[[:space:]]*config_path[[:space:]]*=.*|      config_path = '/etc/containerd/certs.d'|" /etc/containerd/config.toml
if ! systemctl is-active --quiet containerd; then systemctl start containerd; else systemctl restart containerd; fi
for _ in $(seq 1 30); do
  if ctr -n k8s.io version >/dev/null 2>&1; then break; fi
  sleep 1
done
