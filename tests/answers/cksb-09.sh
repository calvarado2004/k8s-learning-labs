#!/usr/bin/env bash
# Reference answer: CKSB 09 — Encrypt Secrets at rest in etcd
set -Eeuo pipefail

KEY=$(head -c 32 /dev/urandom | base64 | tr -d '\n')
sudo mkdir -p /etc/kubernetes/encryption
sudo tee /etc/kubernetes/encryption/encryption-config.yaml >/dev/null <<EOF
apiVersion: apiserver.config.k8s.io/v1
kind: EncryptionConfiguration
resources:
- resources:
  - secrets
  providers:
  - aescbc:
      keys:
      - name: key1
        secret: $KEY
  - identity: {}
EOF
sudo python3 - <<'PY'
import os, yaml

p = '/etc/kubernetes/manifests/kube-apiserver.yaml'
d = yaml.safe_load(open(p))
c = d['spec']['containers'][0]
cmd = c['command']
flag = '--encryption-provider-config=/etc/kubernetes/encryption/encryption-config.yaml'
cmd[:] = [x for x in cmd if not x.startswith('--encryption-provider-config=')]
cmd.append(flag)
vols = d['spec'].setdefault('volumes', [])
if not any(v.get('name') == 'encryption-config' for v in vols):
    vols.append({'name': 'encryption-config',
                 'hostPath': {'path': '/etc/kubernetes/encryption', 'type': 'DirectoryOrCreate'}})
mounts = c.setdefault('volumeMounts', [])
if not any(m.get('name') == 'encryption-config' for m in mounts):
    mounts.append({'name': 'encryption-config',
                   'mountPath': '/etc/kubernetes/encryption', 'readOnly': True})
tmp = p + '.tmp'
mode = os.stat(p).st_mode & 0o7777
with open(tmp, 'w') as fh:
    yaml.safe_dump(d, fh, sort_keys=False)
os.chmod(tmp, mode)
os.replace(tmp, p)
PY
sleep 8
for i in $(seq 1 90); do
  kubectl get --raw=/readyz >/dev/null 2>&1 && break
  sleep 2
done
kubectl get --raw=/readyz >/dev/null
kubectl -n cksb-crypto get secret ledger-token -o json | kubectl replace -f -
kubectl get secrets -A -o json | kubectl replace -f - >/dev/null || true
sudo ETCDCTL_API=3 etcdctl --endpoints=https://127.0.0.1:2379 --cacert=/etc/kubernetes/pki/etcd/ca.crt --cert=/etc/kubernetes/pki/etcd/server.crt --key=/etc/kubernetes/pki/etcd/server.key get /registry/secrets/cksb-crypto/ledger-token --print-value-only | base64 | head -2
