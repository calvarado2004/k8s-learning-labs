#!/usr/bin/env bash
# Reference answer: CKSB 15 — Enforce image scanning with ImagePolicyWebhook
set -Eeuo pipefail

sudo mkdir -p /etc/kubernetes/admission-control
sudo tee /etc/kubernetes/admission-control/image-policy-webhook-conf.yaml >/dev/null <<'EOF'
apiVersion: apiserver.config.k8s.io/v1
kind: AdmissionConfiguration
plugins:
- name: ImagePolicyWebhook
  path: /etc/kubernetes/admission-control/imagepolicyconfig.yaml
EOF
sudo tee /etc/kubernetes/admission-control/imagepolicyconfig.yaml >/dev/null <<'EOF'
imagePolicy:
  kubeConfigFile: /etc/kubernetes/admission-control/trivy-scanner.kubeconfig
  allowTTL: 50
  denyTTL: 50
  retryBackoff: 500
  defaultAllow: true
EOF
sudo tee /etc/kubernetes/admission-control/trivy-scanner.kubeconfig >/dev/null <<'EOF'
apiVersion: v1
kind: Config
clusters:
- name: trivy-scanner
  cluster:
    server: http://127.0.0.1:18080/scan
users:
- name: admin
  user: {}
contexts:
- name: admin
  context:
    cluster: trivy-scanner
    user: admin
current-context: admin
EOF

sudo python3 - <<'PY'
import os, yaml

p = '/etc/kubernetes/manifests/kube-apiserver.yaml'
d = yaml.safe_load(open(p))
c = d['spec']['containers'][0]
cmd = c['command']
new_cmd = []
found = False
for x in cmd:
    if x.startswith('--enable-admission-plugins='):
        found = True
        plugins = [p.strip() for p in x.split('=', 1)[1].split(',') if p.strip()]
        if 'ImagePolicyWebhook' not in plugins:
            plugins.append('ImagePolicyWebhook')
        new_cmd.append('--enable-admission-plugins=' + ','.join(plugins))
    elif x.startswith('--admission-control-config-file='):
        continue
    else:
        new_cmd.append(x)
if not found:
    new_cmd.append('--enable-admission-plugins=ImagePolicyWebhook')
new_cmd.append('--admission-control-config-file=/etc/kubernetes/admission-control/image-policy-webhook-conf.yaml')
cmd[:] = new_cmd
vols = d['spec'].setdefault('volumes', [])
if not any(v.get('name') == 'admission-control' for v in vols):
    vols.append({'name': 'admission-control',
                 'hostPath': {'path': '/etc/kubernetes/admission-control', 'type': 'DirectoryOrCreate'}})
mounts = c.setdefault('volumeMounts', [])
if not any(m.get('name') == 'admission-control' for m in mounts):
    mounts.append({'name': 'admission-control',
                   'mountPath': '/etc/kubernetes/admission-control', 'readOnly': True})
tmp = p + '.tmp'
mode = os.stat(p).st_mode & 0o7777
with open(tmp, 'w') as fh:
    yaml.safe_dump(d, fh, sort_keys=False)
os.chmod(tmp, mode)
os.replace(tmp, p)
PY
sleep 8
for i in $(seq 1 120); do
  kubectl get --raw=/readyz >/dev/null 2>&1 && break
  sleep 2
done
kubectl get --raw=/readyz >/dev/null

cat <<'EOF' | kubectl apply -f -
apiVersion: apps/v1
kind: Deployment
metadata:
  name: legacy-web
  namespace: cksb-imagepolicy
spec:
  replicas: 1
  selector:
    matchLabels:
      app: legacy-web
  template:
    metadata:
      labels:
        app: legacy-web
    spec:
      containers:
      - name: web
        image: nginx:1.14.2
EOF
for i in $(seq 1 40); do
  kubectl -n cksb-imagepolicy get events --field-selector reason=FailedCreate -o jsonpath='{.items[*].message}' 2>/dev/null | grep -qi 'image policy webhook' && break
  sleep 2
done
kubectl -n cksb-imagepolicy get events --sort-by=.lastTimestamp
