#!/usr/bin/env bash
# Reference answer: CKSB 02 — Harden the kubelet on worker-1
set -Eeuo pipefail

sudo python3 - <<'PY'
import subprocess, yaml

def get_cfg():
    return subprocess.run(
        ["sudo", "docker", "exec", "labs-worker-1", "cat", "/var/lib/kubelet/config.yaml"],
        text=True, capture_output=True, check=True).stdout

cfg = yaml.safe_load(get_cfg())
cfg.setdefault("authentication", {}).setdefault("anonymous", {})["enabled"] = False
cfg.setdefault("authorization", {})["mode"] = "Webhook"
subprocess.run(
    ["sudo", "docker", "exec", "-i", "labs-worker-1", "sh", "-c",
     "cat > /var/lib/kubelet/config.yaml"],
    input=yaml.safe_dump(cfg, sort_keys=False), text=True, check=True)
PY
sudo docker exec labs-worker-1 systemctl restart kubelet
kubectl wait node/labs-worker-1 --for=condition=Ready --timeout=150s
