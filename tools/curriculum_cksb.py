"""Original CKS B practice catalogue for K8s Learning Labs.

A second, independent 17-exercise CKS practice set. The original CKS set is
presented as CKS A. Uses the public Linux Foundation CKS domains.
"""

META = {
    "name": "K8s Learning Labs — CKS B",
    "source": "Original CKS B exercises for K8s Learning Labs, aligned to the public Linux Foundation CKS competencies (Kubernetes v1.37).",
    "clusterVersion": "v1.37.4",
    "total": 17,
    "timeLimitMinutes": 120,
}

CS = "Cluster Setup"
CH = "Cluster Hardening"
SH = "System Hardening"
MV = "Microservice Vulnerabilities"
SC = "Supply Chain Security"
MLR = "Monitoring, Logging and Runtime Security"

SCENARIOS = [
{
    "id": 1,
    "title": "Lock down egress with a default-deny NetworkPolicy",
    "category": CS,
    "instance": "labs-control",
    "domain": CS,
    "topics": ["NetworkPolicy", "egress", "DNS"],
    "docs": [
        {"title": "Network Policies", "url": "https://kubernetes.io/docs/concepts/services-networking/network-policies/"},
    ],
    "prompt": """<p>Namespace <code>cksb-net</code> runs Deployment <code>api</code> (label <code>app=api</code>, port 80, Service <code>api</code>) and Deployment <code>client</code>. Another namespace, <code>cksb-other</code>, runs a Service called <code>blocked</code>.</p>
<p>Create NetworkPolicy <code>egress-guard</code> in namespace <code>cksb-net</code> that selects every Pod in that namespace and applies to <strong>Egress</strong> only. It must:</p>
<ul><li>allow DNS to Pods in <code>kube-system</code> on UDP and TCP port 53;</li>
<li>allow TCP port 80 to Pods labelled <code>app=api</code> in the same namespace;</li>
<li>deny all other egress.</li></ul>
<p>Verify from <code>client</code> that <code>api.cksb-net.svc.cluster.local</code> is reachable and DNS works, while <code>blocked.cksb-other.svc.cluster.local</code> is not.</p>""",
    "hints": [
        "An empty <code>podSelector: {}</code> selects all Pods in the namespace.",
        "Use one egress rule for DNS with <code>namespaceSelector.matchLabels.kubernetes.io/metadata.name: kube-system</code>, and one with <code>podSelector.matchLabels.app: api</code>.",
        "Set <code>policyTypes: [\"Egress\"]</code>.",
    ],
    "solution": [{"title": "Create the egress NetworkPolicy", "text": "", "code": r"""cat <<'EOF' | kubectl apply -f -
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
kubectl -n cksb-net exec deployment/client -- wget -q -T 3 -O - http://blocked.cksb-other.svc.cluster.local/ || echo "blocked as intended" """}],
    "points": 1,
},
{
    "id": 2,
    "title": "Harden the kubelet on worker-1",
    "category": CS,
    "instance": "labs-control",
    "domain": CS,
    "topics": ["kubelet", "CIS benchmark", "anonymous authentication", "authorization"],
    "docs": [
        {"title": "Kubelet configuration", "url": "https://kubernetes.io/docs/reference/config-api/kubelet-config.v1beta1/"},
        {"title": "Kubelet authentication and authorization", "url": "https://kubernetes.io/docs/reference/access-authn-authz/kubelet-authn-authz/"},
    ],
    "prompt": """<p>The worker node <code>labs-worker-1</code> (the node container of that name) is running its kubelet with insecure settings: anonymous authentication is enabled and the authorization mode is <code>AlwaysAllow</code>.</p>
<p>Inside <code>labs-worker-1</code>, edit <code>/var/lib/kubelet/config.yaml</code> so that:</p>
<ul><li><code>authentication.anonymous.enabled</code> is <code>false</code>;</li>
<li><code>authorization.mode</code> is <code>Webhook</code>.</li></ul>
<p>Then restart the kubelet on that node. Do not change any other node. <code>labs-worker-1</code> must be Ready again and anonymous requests to its kubelet API must be rejected.</p>""",
    "hints": [
        "Reach the node with <code>sudo docker exec labs-worker-1 ...</code> from the control-plane VM.",
        "The node container has <code>python3</code> with PyYAML available on the VM; you can read the file, change the two fields, and write it back with <code>sudo docker exec -i</code>.",
        "Restart with <code>sudo docker exec labs-worker-1 systemctl restart kubelet</code>, then wait for <code>node/labs-worker-1</code> to be Ready.",
    ],
    "solution": [{"title": "Fix the kubelet config and restart it", "text": "", "code": r"""sudo python3 - <<'PY'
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
kubectl wait node/labs-worker-1 --for=condition=Ready --timeout=150s"""}],
    "points": 1,
},
{
    "id": 3,
    "title": "Disable anonymous authentication on the API server",
    "category": CH,
    "instance": "labs-control",
    "domain": CH,
    "topics": ["kube-apiserver", "static Pod", "anonymous authentication"],
    "docs": [
        {"title": "Anonymous authenticator", "url": "https://kubernetes.io/docs/reference/access-authn-authz/authentication/#anonymous-authenticator-configuration"},
        {"title": "Static Pods", "url": "https://kubernetes.io/docs/concepts/workloads/pods/static-pods/"},
    ],
    "prompt": """<p>The kube-apiserver on <code>labs-control</code> still accepts anonymous requests: an unauthenticated request such as <code>curl -sk https://127.0.0.1:6443/api</code> returns <code>403</code> rather than <code>401</code>.</p>
<p>Disable anonymous authentication by setting <code>--anonymous-auth=false</code> on the kube-apiserver static Pod in <code>/etc/kubernetes/manifests/kube-apiserver.yaml</code>.</p>
<p>Preserve every existing flag, volume and mount. The kubelet restarts the static Pod automatically when the manifest changes. The API server must become Ready and authenticated <code>kubectl</code> must keep working; unauthenticated requests to <code>/api</code> must then return <code>401</code>.</p>""",
    "hints": [
        "Edit the command list of the <code>kube-apiserver</code> container; append <code>--anonymous-auth=false</code>.",
        "Write the manifest atomically (temporary file in the same directory) so kubelet does not read a partial YAML file.",
        "Poll the unauthenticated HTTP status until it becomes <code>401</code>, then confirm <code>kubectl get --raw=/readyz</code> succeeds.",
    ],
    "solution": [{"title": "Set --anonymous-auth=false and restart the static Pod", "text": "", "code": r"""sudo python3 - <<'PY'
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
curl -sk -o /dev/null -w '%{http_code}' https://127.0.0.1:6443/api; echo"""}],
    "points": 1,
},
{
    "id": 4,
    "title": "Scope a cluster-wide pod-deleter binding to one namespace",
    "category": CH,
    "instance": "labs-control",
    "domain": CH,
    "topics": ["RBAC", "ClusterRoleBinding", "RoleBinding", "least privilege"],
    "docs": [
        {"title": "Using RBAC authorization", "url": "https://kubernetes.io/docs/reference/access-authn-authz/rbac/"},
    ],
    "prompt": """<p>ServiceAccount <code>deploy-bot</code> in namespace <code>cksb-rbac</code> currently has cluster-wide permission to delete Pods through ClusterRoleBinding <code>deploy-bot-pods</code> and ClusterRole <code>pod-deleter</code>.</p>
<p>Replace that cluster-wide access with namespace-scoped access:</p>
<ul><li>delete the ClusterRoleBinding <code>deploy-bot-pods</code>;</li>
<li>create RoleBinding <code>deploy-bot-pods</code> in namespace <code>cksb-deploy</code>, binding the existing ClusterRole <code>pod-deleter</code> to <code>system:serviceaccount:cksb-rbac:deploy-bot</code>.</li></ul>
<p>Afterward <code>deploy-bot</code> must be able to delete Pods in <code>cksb-deploy</code> and nowhere else. Do not modify the ClusterRole or create new permissions.</p>""",
    "hints": [
        "A RoleBinding can reference a ClusterRole and a ServiceAccount from another namespace.",
        "<code>kubectl -n cksb-deploy create rolebinding deploy-bot-pods --clusterrole=pod-deleter --serviceaccount=cksb-rbac:deploy-bot</code>.",
        "Check with <code>kubectl auth can-i delete pods -n cksb-deploy --as=system:serviceaccount:cksb-rbac:deploy-bot</code>.",
    ],
    "solution": [{"title": "Move the permission into a RoleBinding", "text": "", "code": """kubectl delete clusterrolebinding deploy-bot-pods --ignore-not-found
kubectl -n cksb-deploy create rolebinding deploy-bot-pods --clusterrole=pod-deleter --serviceaccount=cksb-rbac:deploy-bot
kubectl auth can-i delete pods -n cksb-deploy --as=system:serviceaccount:cksb-rbac:deploy-bot
kubectl auth can-i delete pods -n cksb-rbac --as=system:serviceaccount:cksb-rbac:deploy-bot || true"""}],
    "points": 1,
},
{
    "id": 5,
    "title": "Read only one Secret by name",
    "category": CH,
    "instance": "labs-control",
    "domain": CH,
    "topics": ["RBAC", "resourceNames", "Secrets", "least privilege"],
    "docs": [
        {"title": "Using RBAC authorization", "url": "https://kubernetes.io/docs/reference/access-authn-authz/rbac/"},
    ],
    "prompt": """<p>ServiceAccount <code>billing-bot</code> in namespace <code>cksb-rbac</code> can currently read and list every Secret in that namespace through Role <code>secret-reader</code> and RoleBinding <code>billing-bot-secrets</code>.</p>
<p>Restrict the existing Role so that <code>billing-bot</code> may only <code>get</code> the Secret named <code>payments-db</code>, using <code>resourceNames</code>. It must not be able to list Secrets or get the Secret <code>payroll-db</code>.</p>
<p>Leave the RoleBinding in place and do not create any new bindings.</p>""",
    "hints": [
        "Keep a single rule with <code>resources: [\"secrets\"]</code>, <code>resourceNames: [\"payments-db\"]</code> and <code>verbs: [\"get\"]</code>.",
        "Remove the <code>list</code> verb: <code>resourceNames</code> cannot scope list requests.",
        "Use <code>kubectl auth can-i get secret/payments-db --as=system:serviceaccount:cksb-rbac:billing-bot -n cksb-rbac</code> to verify.",
    ],
    "solution": [{"title": "Replace the Role rules with a named-Secret rule", "text": "", "code": """kubectl -n cksb-rbac patch role secret-reader --type=json -p='[{"op":"replace","path":"/rules","value":[{"apiGroups":[""],"resources":["secrets"],"resourceNames":["payments-db"],"verbs":["get"]}]}]'
kubectl -n cksb-rbac auth can-i get secret/payments-db --as=system:serviceaccount:cksb-rbac:billing-bot
kubectl -n cksb-rbac auth can-i get secret/payroll-db --as=system:serviceaccount:cksb-rbac:billing-bot || true
kubectl -n cksb-rbac auth can-i list secrets --as=system:serviceaccount:cksb-rbac:billing-bot || true"""}],
    "points": 1,
},
{
    "id": 6,
    "title": "Give a read-only Deployment a writable log volume",
    "category": SH,
    "instance": "labs-control",
    "domain": SH,
    "topics": ["Pod hardening", "readOnlyRootFilesystem", "emptyDir", "troubleshooting"],
    "docs": [
        {"title": "Configure a Security Context for a Pod or Container", "url": "https://kubernetes.io/docs/tasks/configure-pod-container/security-context/"},
        {"title": "Volumes — emptyDir", "url": "https://kubernetes.io/docs/concepts/storage/volumes/#emptydir"},
    ],
    "prompt": """<p>Deployment <code>journal-writer</code> in namespace <code>cksb-hardening</code> is crashing because its container has a read-only root filesystem while the application writes to <code>/var/log/journal</code>.</p>
<p>Keep all existing hardening (read-only root filesystem, non-root user, seccomp RuntimeDefault, no privilege escalation and dropped capabilities) and repair the Deployment by adding a writable <code>emptyDir</code> volume named <code>journal</code>, mounted at <code>/var/log/journal</code>.</p>
<p>The Pod must become Ready and keep appending to <code>/var/log/journal/run.log</code>.</p>""",
    "hints": [
        "Patch the Deployment's pod template rather than relaxing its security context.",
        "Add a volume <code>{name: journal, emptyDir: {}}</code> and a volumeMount for the <code>writer</code> container with <code>mountPath: /var/log/journal</code>.",
        "After patching, run <code>kubectl -n cksb-hardening rollout status deployment/journal-writer</code> and inspect the log file inside the Pod.",
    ],
    "solution": [{"title": "Mount a writable emptyDir at the log directory", "text": "", "code": """kubectl -n cksb-hardening patch deployment journal-writer --type=json -p='[{"op":"add","path":"/spec/template/spec/volumes","value":[{"name":"journal","emptyDir":{}}]},{"op":"add","path":"/spec/template/spec/containers/0/volumeMounts","value":[{"name":"journal","mountPath":"/var/log/journal"}]}]'
kubectl -n cksb-hardening rollout status deployment/journal-writer --timeout=180s
kubectl -n cksb-hardening exec deployment/journal-writer -- tail -n 1 /var/log/journal/run.log"""}],
    "points": 1,
},
{
    "id": 7,
    "title": "Apply a localhost seccomp profile",
    "category": SH,
    "instance": "labs-control",
    "domain": SH,
    "topics": ["seccomp", "Localhost profile", "kubelet seccomp root"],
    "docs": [
        {"title": "Restrict a Container's Syscalls with seccomp", "url": "https://kubernetes.io/docs/tutorials/security/seccomp/"},
    ],
    "prompt": """<p>The kubelet seccomp root on worker <code>labs-worker-1</code> already contains the profile <code>profiles/no-chmod.json</code>. It allows normal syscalls but returns <code>EPERM</code> for <code>chmod</code>, <code>fchmod</code> and <code>fchmodat</code>.</p>
<p>Create Pod <code>seccomp-sandbox</code> in namespace <code>cksb-hardening</code> with one container named <code>app</code>, image <code>busybox:1.36</code>, command <code>sleep 3600</code>, pinned to node <code>labs-worker-1</code>.</p>
<p>Use the pod security context to apply the Localhost seccomp profile with <code>localhostProfile: profiles/no-chmod.json</code>. The Pod must become Ready, and a <code>chmod</code> executed inside the container must fail with <em>Operation not permitted</em>.</p>""",
    "hints": [
        "Set <code>securityContext.seccompProfile.type: Localhost</code> and <code>localhostProfile: profiles/no-chmod.json</code> at Pod level.",
        "The profile path is relative to the kubelet's seccomp root; do not prefix it with <code>/var/lib/kubelet/seccomp</code>.",
        "Test with <code>kubectl -n cksb-hardening exec seccomp-sandbox -- sh -c 'touch /tmp/x; chmod 600 /tmp/x'</code>.",
    ],
    "solution": [{"title": "Create the Pod with the Localhost seccomp profile", "text": "", "code": r"""cat <<'EOF' | kubectl apply -f -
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
kubectl -n cksb-hardening exec seccomp-sandbox -- sh -c 'touch /tmp/x && chmod 600 /tmp/x' || true"""}],
    "points": 1,
},
{
    "id": 8,
    "title": "Block hostPath Pods with baseline Pod Security",
    "category": MV,
    "instance": "labs-control",
    "domain": MV,
    "topics": ["Pod Security Admission", "baseline", "hostPath"],
    "docs": [
        {"title": "Pod Security Admission", "url": "https://kubernetes.io/docs/concepts/security/pod-security-admission/"},
        {"title": "Pod Security Standards", "url": "https://kubernetes.io/docs/concepts/security/pod-security-standards/"},
    ],
    "prompt": """<p>Namespace <code>cksb-psa</code> currently has no Pod Security enforcement.</p>
<p>Label the namespace so Pod Security Admission enforces the <strong>baseline</strong> profile for the <strong>latest</strong> version:</p>
<ul><li><code>pod-security.kubernetes.io/enforce=baseline</code></li>
<li><code>pod-security.kubernetes.io/enforce-version=latest</code></li></ul>
<p>Then create Deployment <code>baseline-app</code> in that namespace with one replica and container <code>app</code>, image <code>busybox:1.36</code>, command <code>sleep 3600</code>. It must comply with baseline and become Ready.</p>
<p>A Pod that uses a <code>hostPath</code> volume must be rejected by admission in <code>cksb-psa</code>.</p>""",
    "hints": [
        "Use <code>kubectl label namespace cksb-psa ... --overwrite</code>.",
        "A plain Pod with only a <code>busybox</code> container satisfies baseline; a <code>hostPath</code> volume is forbidden by baseline.",
        "Pod Security Admission applies to server-side dry-run requests, so you can test the rejection with <code>kubectl apply --dry-run=server -f -</code>.",
    ],
    "solution": [{"title": "Enforce baseline and create a compliant Deployment", "text": "", "code": r"""kubectl label namespace cksb-psa pod-security.kubernetes.io/enforce=baseline pod-security.kubernetes.io/enforce-version=latest --overwrite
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
kubectl -n cksb-psa rollout status deployment/baseline-app --timeout=120s"""}],
    "points": 1,
},
{
    "id": 9,
    "title": "Encrypt Secrets at rest in etcd",
    "category": MV,
    "instance": "labs-control",
    "domain": MV,
    "topics": ["EncryptionConfiguration", "aescbc", "etcd", "kube-apiserver"],
    "docs": [
        {"title": "Encrypting Confidential Data at Rest", "url": "https://kubernetes.io/docs/tasks/administer-cluster/encrypt-data/"},
        {"title": "EncryptionConfiguration reference", "url": "https://kubernetes.io/docs/reference/config-api/apiserver-config.v1/"},
    ],
    "prompt": """<p>Namespace <code>cksb-crypto</code> contains Secret <code>ledger-token</code>. The cluster currently stores Secrets unencrypted in etcd.</p>
<p>Create an EncryptionConfiguration at <code>/etc/kubernetes/encryption/encryption-config.yaml</code> that encrypts <code>secrets</code> with an <code>aescbc</code> key (a valid 32-byte key, base64-encoded), with <code>identity</code> as the fallback.</p>
<p>Configure kube-apiserver to use it with <code>--encryption-provider-config=/etc/kubernetes/encryption/encryption-config.yaml</code>, and make the directory available inside the static Pod with a hostPath volume and a read-only mount. The kubelet restarts kube-apiserver automatically when its manifest changes; wait until the API server is Ready.</p>
<p>Rewrite the existing Secret objects so they are stored encrypted. <code>ledger-token</code> must still return its original data through <code>kubectl</code>, but the value stored in etcd for <code>/registry/secrets/cksb-crypto/ledger-token</code> must be encrypted (it starts with <code>k8s:enc:aescbc:v1:</code> and contains no plaintext token).</p>
<p>Do not break the cluster.</p>""",
    "hints": [
        "The valid providers are <code>aescbc</code> (with <code>keys: [{name: ..., secret: base64}]</code>) followed by <code>identity: {}</code>.",
        "<code>kubectl -n cksb-crypto get secret ledger-token -o json | kubectl replace -f -</code> forces a write through the new encryption provider.",
        "Verify raw storage with <code>sudo ETCDCTL_API=3 etcdctl --endpoints=https://127.0.0.1:2379 --cacert=/etc/kubernetes/pki/etcd/ca.crt --cert=/etc/kubernetes/pki/etcd/server.crt --key=/etc/kubernetes/pki/etcd/server.key get /registry/secrets/cksb-crypto/ledger-token</code>.",
        "The config file must be on a hostPath volume because the kube-apiserver static Pod runs from a host manifest.",
    ],
    "solution": [{"title": "Create the encryption config and enable it", "text": "", "code": r"""KEY=$(head -c 32 /dev/urandom | base64 | tr -d '\n')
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
sudo ETCDCTL_API=3 etcdctl --endpoints=https://127.0.0.1:2379 --cacert=/etc/kubernetes/pki/etcd/ca.crt --cert=/etc/kubernetes/pki/etcd/server.crt --key=/etc/kubernetes/pki/etcd/server.key get /registry/secrets/cksb-crypto/ledger-token --print-value-only | base64 | head -2"""}],
    "points": 1,
},
{
    "id": 10,
    "title": "Project a ServiceAccount token with an audience",
    "category": MV,
    "instance": "labs-control",
    "domain": MV,
    "topics": ["serviceAccountToken projection", "audience", "ServiceAccount", "automount"],
    "docs": [
        {"title": "ServiceAccount token volume projection", "url": "https://kubernetes.io/docs/tasks/configure-pod-container/configure-service-account/#serviceaccount-token-volume-projection"},
    ],
    "prompt": """<p>ServiceAccount <code>vault-reader</code> exists in namespace <code>cksb-tokens</code>.</p>
<p>Create Deployment <code>vault-client</code> in namespace <code>cksb-tokens</code> with one replica, a single container named <code>client</code> using image <code>busybox:1.36</code> and command <code>sleep 3600</code>. It must run as ServiceAccount <code>vault-reader</code>.</p>
<p>The Pod must <strong>not</strong> auto-mount the default API token. Instead, mount a projected ServiceAccount token at <code>/var/run/secrets/tokens/vault-token</code> with:</p>
<ul><li>audience <code>vault.labs.local</code>;</li>
<li>expirationSeconds <code>600</code>.</li></ul>
<p>Verify the token's <code>aud</code> claim is <code>vault.labs.local</code> and that <code>/var/run/secrets/kubernetes.io/serviceaccount/token</code> does not exist in the container.</p>""",
    "hints": [
        "Set <code>serviceAccountName: vault-reader</code> and <code>automountServiceAccountToken: false</code> in the pod spec.",
        "Use a <code>projected</code> volume with a <code>serviceAccountToken</code> source and <code>path: vault-token</code>; mount the volume at <code>/var/run/secrets/tokens</code>.",
        "Decode the second JWT segment (base64url) inside the container to inspect <code>aud</code> and <code>sub</code>.",
    ],
    "solution": [{"title": "Create the Deployment with a projected token", "text": "", "code": r"""cat <<'EOF' | kubectl apply -f -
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
kubectl -n cksb-tokens exec deployment/vault-client -- sh -c 'cat /var/run/secrets/tokens/vault-token; echo; ls -l /var/run/secrets/kubernetes.io/serviceaccount 2>&1 || true'"""}],
    "points": 1,
},
{
    "id": 11,
    "title": "Allow only same-namespace app traffic to a service",
    "category": MV,
    "instance": "labs-control",
    "domain": MV,
    "topics": ["NetworkPolicy", "ingress", "namespaceSelector", "podSelector"],
    "docs": [
        {"title": "Network Policies", "url": "https://kubernetes.io/docs/concepts/services-networking/network-policies/"},
    ],
    "prompt": """<p>Namespace <code>cksb-micro</code> runs Deployments <code>ledger</code> (label <code>app=ledger</code>, port 80, Service <code>ledger</code>), <code>app-client</code> (label <code>app=app</code>) and <code>intruder</code> (label <code>app=intruder</code>). Namespace <code>cksb-partner</code> runs Deployment <code>partner</code>.</p>
<p>Create NetworkPolicy <code>ledger-from-app</code> in namespace <code>cksb-micro</code> that selects Pods labelled <code>app=ledger</code> and applies to <strong>Ingress</strong> only. It must allow TCP port 80 only from Pods labelled <code>app=app</code> in the <em>same</em> namespace, and deny all other ingress to those Pods.</p>
<p>Verify <code>app-client</code> can reach <code>ledger</code>, while <code>intruder</code> and <code>partner</code> cannot.</p>""",
    "hints": [
        "Use an <code>ingress</code> rule with <code>from: [{podSelector: {matchLabels: {app: app}}}]</code> and no <code>namespaceSelector</code>.",
        "Omitting <code>namespaceSelector</code> restricts the peer to the NetworkPolicy's own namespace.",
        "After applying, test with <code>kubectl -n cksb-micro exec deployment/intruder -- wget -q -T 3 -O - http://ledger/</code>; it should fail.",
    ],
    "solution": [{"title": "Create the ingress NetworkPolicy", "text": "", "code": r"""cat <<'EOF' | kubectl apply -f -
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
kubectl -n cksb-partner exec deployment/partner -- wget -q -T 3 -O - http://ledger.cksb-micro.svc.cluster.local/ || echo "partner blocked" """}],
    "points": 1,
},
{
    "id": 12,
    "title": "Replace a hardcoded password with a Secret",
    "category": MV,
    "instance": "labs-control",
    "domain": MV,
    "topics": ["Secrets", "secretKeyRef", "hardcoded credentials"],
    "docs": [
        {"title": "Secrets", "url": "https://kubernetes.io/docs/concepts/configuration/secret/"},
        {"title": "Define Environment Variables for a Container", "url": "https://kubernetes.io/docs/tasks/inject-data-application/define-environment-variable-container/"},
    ],
    "prompt": """<p>Deployment <code>payments-api</code> in namespace <code>cksb-credentials</code> stores its database password as a literal environment variable <code>DB_PASSWORD</code>.</p>
<p>The exact password is in <code>/opt/course/cksb/12/password.txt</code>.</p>
<ul><li>Create Secret <code>payments-db</code> in <code>cksb-credentials</code> with key <code>password</code> containing that value.</li>
<li>Update Deployment <code>payments-api</code> so <code>DB_PASSWORD</code> comes from a <code>secretKeyRef</code> to <code>payments-db</code> key <code>password</code>, not a literal value.</li>
<li>Remove the hardcoded value from the container environment. The Pod must stay Ready and <code>printenv DB_PASSWORD</code> inside it must return the password.</li></ul>""",
    "hints": [
        "Create the Secret with <code>kubectl -n cksb-credentials create secret generic payments-db --from-file=password=/opt/course/cksb/12/password.txt</code>.",
        "Replace the container's <code>env</code> entry with <code>valueFrom.secretKeyRef: {name: payments-db, key: password}</code>.",
        "Watch the Deployment rollout and then verify with <code>kubectl exec ... -- printenv DB_PASSWORD</code>.",
    ],
    "solution": [{"title": "Create the Secret and switch the env var to secretKeyRef", "text": "", "code": r"""kubectl -n cksb-credentials create secret generic payments-db --from-file=password=/opt/course/cksb/12/password.txt --dry-run=client -o yaml | kubectl apply -f -
kubectl -n cksb-credentials patch deployment payments-api --type=json -p='[{"op":"replace","path":"/spec/template/spec/containers/0/env","value":[{"name":"DB_PASSWORD","valueFrom":{"secretKeyRef":{"name":"payments-db","key":"password"}}}]}]'
kubectl -n cksb-credentials rollout status deployment/payments-api --timeout=120s
kubectl -n cksb-credentials exec deployment/payments-api -- printenv DB_PASSWORD"""}],
    "points": 1,
},
{
    "id": 13,
    "title": "Pin a Deployment image by digest",
    "category": SC,
    "instance": "labs-control",
    "domain": SC,
    "topics": ["image digest", "Deployment", "supply chain integrity"],
    "docs": [
        {"title": "Images", "url": "https://kubernetes.io/docs/concepts/containers/images/"},
    ],
    "prompt": """<p>Deployment <code>source-app</code> in namespace <code>cksb-supply</code> runs image <code>busybox:1.36</code>.</p>
<p>Find the exact image digest of its running Pod and create Deployment <code>pinned-app</code> in the same namespace with one replica, using the same image pinned by that SHA-256 digest (for example <code>busybox:1.36@sha256:...</code>). It must become Ready.</p>
<p>Do not modify <code>source-app</code>.</p>""",
    "hints": [
        "Read <code>status.containerStatuses[0].imageID</code> from the source Pod; it contains <code>@sha256:...</code>.",
        "Construct the image reference by appending <code>@sha256:...</code> to <code>busybox:1.36</code>.",
        "Use a Deployment with a <code>sleep 3600</code> command so the container stays Running.",
    ],
    "solution": [{"title": "Resolve the digest and create pinned-app", "text": "", "code": r"""DIGEST=$(kubectl -n cksb-supply get pod -l app=source-app -o jsonpath='{.items[0].status.containerStatuses[0].imageID}' | sed 's#.*@##')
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
kubectl -n cksb-supply rollout status deployment/pinned-app --timeout=180s"""}],
    "points": 1,
},
{
    "id": 14,
    "title": "Restrict images with a ValidatingAdmissionPolicy allowlist",
    "category": SC,
    "instance": "labs-control",
    "domain": SC,
    "topics": ["ValidatingAdmissionPolicy", "image allowlist", "CEL"],
    "docs": [
        {"title": "Validating Admission Policy", "url": "https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/"},
    ],
    "prompt": """<p>Namespace <code>cksb-admission</code> is labelled <code>supplychain=enforce</code>.</p>
<p>Create ValidatingAdmissionPolicy <code>trusted-repository</code> and ValidatingAdmissionPolicyBinding <code>trusted-repository-binding</code> so that, in namespaces labelled <code>supplychain=enforce</code>, only Pods whose regular containers use the exact image <code>busybox:1.36</code> are admitted.</p>
<ul><li>The policy must match v1 Pod <code>CREATE</code> and <code>UPDATE</code>.</li>
<li>Use <code>validationActions: [Deny]</code> and a clear rejection message.</li>
<li>The binding must match only namespaces labelled <code>supplychain=enforce</code>.</li></ul>
<p>A Pod using <code>busybox:1.36</code> must be admitted, while a Pod using <code>nginx:1.30.9</code> must be rejected with the policy's message.</p>""",
    "hints": [
        "Use a CEL validation such as <code>object.spec.containers.all(c, c.image == 'busybox:1.36')</code>.",
        "Set <code>matchConstraints.resourceRules</code> for <code>apiGroups: [\"\"]</code>, <code>apiVersions: [\"v1\"]</code> and <code>resources: [\"pods\"]</code> with operations <code>CREATE</code> and <code>UPDATE</code>.",
        "Test admission with <code>kubectl apply --dry-run=server -f -</code>.",
    ],
    "solution": [{"title": "Create the policy and binding", "text": "", "code": r"""cat <<'EOF' | kubectl apply -f -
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
EOF"""}],
    "points": 1,
},
{
    "id": 15,
    "title": "Enforce image scanning with ImagePolicyWebhook",
    "category": SC,
    "instance": "labs-control",
    "domain": SC,
    "topics": ["ImagePolicyWebhook", "admission controller", "Trivy", "image scanning", "Events"],
    "docs": [
        {"title": "Image Policy Webhooks on Kubernetes (lab guide)", "url": "https://calvarado04.com/image-policy-webhooks-on-kubernetes-image-scanner-admission-controller/"},
        {"title": "go-trivy-scanner", "url": "https://github.com/calvarado2004/go-trivy-scanner"},
        {"title": "Admission control in Kubernetes", "url": "https://kubernetes.io/docs/reference/access-authn-authz/admission-controllers/"},
    ],
    "prompt": """<p><strong>Image policy admission.</strong> This exercise follows the lab guide <a href="https://calvarado04.com/image-policy-webhooks-on-kubernetes-image-scanner-admission-controller/">Image Policy Webhooks on Kubernetes</a> and uses the scanner project <a href="https://github.com/calvarado2004/go-trivy-scanner">go-trivy-scanner</a>.</p>
<p>A Trivy image-policy scanner is already running on this control-plane node at <code>http://127.0.0.1:18080/scan</code>. It implements the legacy <code>ImagePolicyWebhook</code> ImageReview API and rejects images that contain more than three CRITICAL vulnerabilities. Each scan can take a few seconds; the image and its vulnerability database are preloaded.</p>
<p>Configure the kube-apiserver to use the ImagePolicyWebhook admission plugin:</p>
<ul><li>create the admission configuration, image policy settings and scanner kubeconfig under <code>/etc/kubernetes/admission-control/</code>;</li>
<li>enable <code>ImagePolicyWebhook</code> in the API server's admission plugins and point it at your AdmissionConfiguration with <code>--admission-control-config-file</code>;</li>
<li>make the directory available inside the kube-apiserver static Pod with a hostPath volume and a read-only mount.</li></ul>
<p>Then prove the policy by creating Deployment <code>legacy-web</code> in namespace <code>cksb-imagepolicy</code> using image <code>nginx:1.14.2</code>. Pods for that Deployment must be rejected by the image policy webhook, and the rejection reason reported by the scanner (including the CRITICAL vulnerability count for <code>nginx:1.14.2</code>) must appear in the namespace Events on the Deployment's ReplicaSet.</p>
<p>An image that passes the policy, such as <code>busybox:1.36</code>, must still be admitted. Do not change the scanner service. The API server must remain Ready. This is the built-in ImagePolicyWebhook admission plugin, not a ValidatingWebhookConfiguration.</p>""",
    "hints": [
        "The AdmissionConfiguration has <code>kind: AdmissionConfiguration</code>, <code>apiVersion: apiserver.config.k8s.io/v1</code> and a <code>plugins</code> entry named <code>ImagePolicyWebhook</code> pointing at an <code>imagepolicyconfig.yaml</code>.",
        "The image policy file has an <code>imagePolicy</code> block with <code>kubeConfigFile</code>, <code>allowTTL</code>, <code>denyTTL</code>, <code>retryBackoff</code> and <code>defaultAllow</code>.",
        "The kubeconfig can use a plain HTTP cluster server: <code>http://127.0.0.1:18080/scan</code>; it is a minimal v1 Config with one cluster, one empty user and one context.",
        "Add <code>--admission-control-config-file=/etc/kubernetes/admission-control/image-policy-webhook-conf.yaml</code> and include <code>ImagePolicyWebhook</code> in <code>--enable-admission-plugins</code>; add a hostPath volume for <code>/etc/kubernetes/admission-control</code> and a read-only volumeMount.",
        "The Deployment itself is admitted; its ReplicaSet controller's Pod create is what the webhook rejects. Inspect Events with <code>kubectl -n cksb-imagepolicy get events --sort-by=.lastTimestamp</code>.",
    ],
    "solution": [{
        "title": "Write the admission configuration and scanner kubeconfig",
        "text": "",
        "code": r"""sudo mkdir -p /etc/kubernetes/admission-control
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
EOF""",
    }, {
        "title": "Enable ImagePolicyWebhook on kube-apiserver",
        "text": "",
        "code": r"""sudo python3 - <<'PY'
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
kubectl get --raw=/readyz >/dev/null""",
    }, {
        "title": "Create the Deployment and inspect the admission rejection",
        "text": "",
        "code": r"""cat <<'EOF' | kubectl apply -f -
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
""",
    }],
    "points": 1,
},
{
    "id": 16,
    "title": "Detect container shells with a Falco rule",
    "category": MLR,
    "instance": "labs-control",
    "domain": MLR,
    "topics": ["Falco", "runtime detection", "shell in container"],
    "docs": [
        {"title": "Falco rules", "url": "https://falco.org/docs/concepts/rules/basic-elements/"},
    ],
    "prompt": """<p>Add an additional Falco rule named <code>Shell Spawned in Container</code> to <code>/etc/falco/falco_rules.local.yaml</code>.</p>
<p>The rule must:</p>
<ul><li>have priority <code>WARNING</code>;</li>
<li>detect a shell process being executed inside a container (accept <code>bash</code>, <code>sh</code>, <code>ash</code> or <code>dash</code>);</li>
<li>include an output that mentions the container name and the process name;</li>
<li>have tags including <code>container</code>, <code>shell</code> and <code>mitre_execution</code>.</li></ul>
<p>Use the file-based YAML rule format already used by the local rules file.</p>""",
    "hints": [
        "A Falco rule is a YAML list item with <code>rule</code>, <code>desc</code>, <code>condition</code>, <code>output</code>, <code>priority</code> and <code>tags</code>.",
        "Use <code>spawned_process and container and proc.name in (bash, sh, ash, dash)</code> as the condition (or the equivalent <code>evt.type in (execve, execveat)</code> form).",
        "Reference <code>%container.name</code> and <code>%proc.name</code> in the output, and keep the existing local file valid YAML.",
    ],
    "solution": [{"title": "Append the rule to the local Falco rules", "text": "", "code": r"""sudo tee -a /etc/falco/falco_rules.local.yaml >/dev/null <<'EOF'

- rule: Shell Spawned in Container
  desc: Detect an interactive shell launched inside a container
  condition: spawned_process and container and proc.name in (bash, sh, ash, dash)
  output: "Shell spawned in container (user=%user.name container=%container.name process=%proc.name parent=%proc.pname cmdline=%proc.cmdline)"
  priority: WARNING
  tags: [container, shell, mitre_execution]
EOF"""}],
    "points": 1,
},
{
    "id": 17,
    "title": "Find the Secret read by a service account in the audit log",
    "category": MLR,
    "instance": "labs-control",
    "domain": MLR,
    "topics": ["audit log", "ServiceAccount", "investigation"],
    "docs": [
        {"title": "Auditing", "url": "https://kubernetes.io/docs/tasks/debug/debug-cluster/audit/"},
    ],
    "prompt": """<p>ServiceAccount <code>night-operator</code> in namespace <code>cksb-audit</code> has read one of the Secrets in that namespace. The cluster's audit log (Metadata level) is written under <code>/etc/kubernetes/audit/logs/</code> and rotates; the files are root-readable.</p>
<p>From the live audit logs, identify which Secret <code>system:serviceaccount:cksb-audit:night-operator</code> read and write only its name to <code>/opt/course/cksb/17/secret.txt</code>.</p>""",
    "hints": [
        "Search all <code>/etc/kubernetes/audit/logs/audit*.log</code> files with <code>sudo</code>.",
        "The audit event has <code>user.username</code>, <code>verb</code>, <code>objectRef.resource</code> and <code>objectRef.name</code>.",
        "A short Python loop over the JSON-lines files is reliable; write only the secret name, no explanation.",
    ],
    "solution": [{"title": "Search the audit logs and extract the Secret name", "text": "", "code": r"""sudo python3 - <<'PY'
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
PY"""}],
    "points": 1,
},
]
