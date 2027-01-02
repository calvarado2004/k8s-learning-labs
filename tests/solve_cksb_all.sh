#!/usr/bin/env bash
# Reference answers for the 17 original CKSB exercises.
set -Eeuo pipefail
say() { printf '\n\033[1;36m[%s]\033[0m %s\n' "$1" "$2"; }
say 01 "Lock down egress with a default-deny NetworkPolicy"
cat <<'EOF' | kubectl apply -f -
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: egress-guard
  namespace: cksb-net
spec:
  podSelector: {}
  policyTypes: ["Egress"]
  egress:
  - to:
    - namespaceSelector:
        matchLabels:
          kubernetes.io/metadata.name: kube-system
    ports:
    - protocol: UDP
      port: 53
    - protocol: TCP
      port: 53
  - to:
    - podSelector:
        matchLabels:
          app: api
    ports:
    - protocol: TCP
      port: 80
EOF
kubectl -n cksb-net exec deployment/client -- nslookup api.cksb-net.svc.cluster.local
kubectl -n cksb-net exec deployment/client -- wget -q -T 3 -O - http://api.cksb-net.svc.cluster.local/ | head -2
kubectl -n cksb-net exec deployment/client -- wget -q -T 3 -O - http://blocked.cksb-other.svc.cluster.local/ || echo "blocked as intended" 
say 02 "Harden the kubelet on worker-1"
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
say 03 "Disable anonymous authentication on the API server"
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
say 04 "Scope a cluster-wide pod-deleter binding to one namespace"
kubectl delete clusterrolebinding deploy-bot-pods --ignore-not-found
kubectl -n cksb-deploy create rolebinding deploy-bot-pods --clusterrole=pod-deleter --serviceaccount=cksb-rbac:deploy-bot
kubectl auth can-i delete pods -n cksb-deploy --as=system:serviceaccount:cksb-rbac:deploy-bot
kubectl auth can-i delete pods -n cksb-rbac --as=system:serviceaccount:cksb-rbac:deploy-bot || true
say 05 "Read only one Secret by name"
kubectl -n cksb-rbac patch role secret-reader --type=json -p='[{"op":"replace","path":"/rules","value":[{"apiGroups":[""],"resources":["secrets"],"resourceNames":["payments-db"],"verbs":["get"]}]}]'
kubectl -n cksb-rbac auth can-i get secret/payments-db --as=system:serviceaccount:cksb-rbac:billing-bot
kubectl -n cksb-rbac auth can-i get secret/payroll-db --as=system:serviceaccount:cksb-rbac:billing-bot || true
kubectl -n cksb-rbac auth can-i list secrets --as=system:serviceaccount:cksb-rbac:billing-bot || true
say 06 "Give a read-only Deployment a writable log volume"
kubectl -n cksb-hardening patch deployment journal-writer --type=json -p='[{"op":"add","path":"/spec/template/spec/volumes","value":[{"name":"journal","emptyDir":{}}]},{"op":"add","path":"/spec/template/spec/containers/0/volumeMounts","value":[{"name":"journal","mountPath":"/var/log/journal"}]}]'
kubectl -n cksb-hardening rollout status deployment/journal-writer --timeout=180s
kubectl -n cksb-hardening exec deployment/journal-writer -- tail -n 1 /var/log/journal/run.log
say 07 "Apply a localhost seccomp profile"
cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata:
  name: seccomp-sandbox
  namespace: cksb-hardening
spec:
  nodeSelector:
    kubernetes.io/hostname: labs-worker-1
  securityContext:
    seccompProfile:
      type: Localhost
      localhostProfile: profiles/no-chmod.json
  containers:
  - name: app
    image: busybox:1.36
    command: ["sh", "-c", "sleep 3600"]
EOF
kubectl wait --for=condition=Ready pod/seccomp-sandbox -n cksb-hardening --timeout=120s
kubectl -n cksb-hardening exec seccomp-sandbox -- sh -c 'touch /tmp/x && chmod 600 /tmp/x' || true
say 08 "Block hostPath Pods with baseline Pod Security"
kubectl label namespace cksb-psa pod-security.kubernetes.io/enforce=baseline pod-security.kubernetes.io/enforce-version=latest --overwrite
cat <<'EOF' | kubectl apply -f -
apiVersion: apps/v1
kind: Deployment
metadata:
  name: baseline-app
  namespace: cksb-psa
spec:
  replicas: 1
  selector:
    matchLabels:
      app: baseline-app
  template:
    metadata:
      labels:
        app: baseline-app
    spec:
      containers:
      - name: app
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
EOF
kubectl -n cksb-psa rollout status deployment/baseline-app --timeout=120s
say 09 "Encrypt Secrets at rest in etcd"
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
say 10 "Project a ServiceAccount token with an audience"
cat <<'EOF' | kubectl apply -f -
apiVersion: apps/v1
kind: Deployment
metadata:
  name: vault-client
  namespace: cksb-tokens
spec:
  replicas: 1
  selector:
    matchLabels:
      app: vault-client
  template:
    metadata:
      labels:
        app: vault-client
    spec:
      serviceAccountName: vault-reader
      automountServiceAccountToken: false
      containers:
      - name: client
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
        volumeMounts:
        - name: vault-token
          mountPath: /var/run/secrets/tokens
          readOnly: true
      volumes:
      - name: vault-token
        projected:
          sources:
          - serviceAccountToken:
              audience: vault.labs.local
              expirationSeconds: 600
              path: vault-token
EOF
kubectl -n cksb-tokens rollout status deployment/vault-client --timeout=120s
kubectl -n cksb-tokens exec deployment/vault-client -- sh -c 'cat /var/run/secrets/tokens/vault-token; echo; ls -l /var/run/secrets/kubernetes.io/serviceaccount 2>&1 || true'
say 11 "Allow only same-namespace app traffic to a service"
cat <<'EOF' | kubectl apply -f -
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: ledger-from-app
  namespace: cksb-micro
spec:
  podSelector:
    matchLabels:
      app: ledger
  policyTypes: ["Ingress"]
  ingress:
  - from:
    - podSelector:
        matchLabels:
          app: app
    ports:
    - protocol: TCP
      port: 80
EOF
kubectl -n cksb-micro exec deployment/app-client -- wget -q -T 3 -O - http://ledger.cksb-micro.svc.cluster.local/ | head -2
kubectl -n cksb-micro exec deployment/intruder -- wget -q -T 3 -O - http://ledger.cksb-micro.svc.cluster.local/ || echo "intruder blocked"
kubectl -n cksb-partner exec deployment/partner -- wget -q -T 3 -O - http://ledger.cksb-micro.svc.cluster.local/ || echo "partner blocked" 
say 12 "Replace a hardcoded password with a Secret"
kubectl -n cksb-credentials create secret generic payments-db --from-file=password=/opt/course/cksb/12/password.txt --dry-run=client -o yaml | kubectl apply -f -
kubectl -n cksb-credentials patch deployment payments-api --type=json -p='[{"op":"replace","path":"/spec/template/spec/containers/0/env","value":[{"name":"DB_PASSWORD","valueFrom":{"secretKeyRef":{"name":"payments-db","key":"password"}}}]}]'
kubectl -n cksb-credentials rollout status deployment/payments-api --timeout=120s
kubectl -n cksb-credentials exec deployment/payments-api -- printenv DB_PASSWORD
say 13 "Pin a Deployment image by digest"
DIGEST=$(kubectl -n cksb-supply get pod -l app=source-app -o jsonpath='{.items[0].status.containerStatuses[0].imageID}' | sed 's#.*@##')
echo "$DIGEST"
cat <<EOF | kubectl apply -f -
apiVersion: apps/v1
kind: Deployment
metadata:
  name: pinned-app
  namespace: cksb-supply
spec:
  replicas: 1
  selector:
    matchLabels:
      app: pinned-app
  template:
    metadata:
      labels:
        app: pinned-app
    spec:
      containers:
      - name: app
        image: busybox:1.36@$DIGEST
        command: ["sh", "-c", "sleep 3600"]
EOF
kubectl -n cksb-supply rollout status deployment/pinned-app --timeout=180s
say 14 "Restrict images with a ValidatingAdmissionPolicy allowlist"
cat <<'EOF' | kubectl apply -f -
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicy
metadata:
  name: trusted-repository
spec:
  failurePolicy: Fail
  matchConstraints:
    resourceRules:
    - apiGroups: [""]
      apiVersions: ["v1"]
      operations: ["CREATE", "UPDATE"]
      resources: ["pods"]
  validations:
  - expression: "object.spec.containers.all(c, c.image == 'busybox:1.36')"
    message: "only the approved image busybox:1.36 may be used"
---
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicyBinding
metadata:
  name: trusted-repository-binding
spec:
  policyName: trusted-repository
  validationActions: ["Deny"]
  matchResources:
    namespaceSelector:
      matchLabels:
        supplychain: enforce
EOF
say 15 "Enforce image scanning with ImagePolicyWebhook"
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

say 16 "Detect container shells with a Falco rule"
sudo tee -a /etc/falco/falco_rules.local.yaml >/dev/null <<'EOF'

- rule: Shell Spawned in Container
  desc: Detect an interactive shell launched inside a container
  condition: spawned_process and container and proc.name in (bash, sh, ash, dash)
  output: "Shell spawned in container (user=%user.name container=%container.name process=%proc.name parent=%proc.pname cmdline=%proc.cmdline)"
  priority: WARNING
  tags: [container, shell, mitre_execution]
EOF
say 17 "Find the Secret read by a service account in the audit log"
sudo python3 - <<'PY'
import glob, json, os

name = None
files = sorted(glob.glob('/etc/kubernetes/audit/logs/audit*.log'),
               key=lambda p: os.path.getmtime(p), reverse=True)
for path in files:
    try:
        lines = open(path, errors='ignore')
    except OSError:
        continue
    for line in lines:
        try:
            event = json.loads(line)
        except Exception:
            continue
        if (event.get('user') or {}).get('username') != 'system:serviceaccount:cksb-audit:night-operator':
            continue
        ref = event.get('objectRef') or {}
        if event.get('verb') == 'get' and ref.get('resource') == 'secrets' \
                and ref.get('namespace') == 'cksb-audit' and ref.get('name'):
            name = ref['name']
            break
    if name:
        break
out = '/opt/course/cksb/17/secret.txt'
open(out, 'w').write((name or '') + '\n')
print(name)
PY
