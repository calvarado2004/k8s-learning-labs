#!/usr/bin/env bash
# Reference answer: CKSB 03 — Disable anonymous authentication on the API server
set -Eeuo pipefail

sudo python3 - <<'PY'
import os, yaml

p = '/etc/kubernetes/manifests/kube-apiserver.yaml'
d = yaml.safe_load(open(p))
cmd = d['spec']['containers'][0]['command']
cmd[:] = [x for x in cmd if not x.startswith('--anonymous-auth=')]
cmd.append('--anonymous-auth=false')
tmp = p + '.tmp'
mode = os.stat(p).st_mode & 0o7777
with open(tmp, 'w') as fh:
    yaml.safe_dump(d, fh, sort_keys=False)
os.chmod(tmp, mode)
os.replace(tmp, p)
PY
for i in $(seq 1 100); do
  code=$(curl -sk -o /dev/null -w '%{http_code}' https://127.0.0.1:6443/api || true)
  [ "$code" = "401" ] && kubectl get --raw=/readyz >/dev/null 2>&1 && break
  sleep 2
done
kubectl get --raw=/readyz >/dev/null
curl -sk -o /dev/null -w '%{http_code}' https://127.0.0.1:6443/api; echo
