# CKS A — worked solutions

Original solutions for the K8s Learning Labs exercises. Try the task first;
then compare one valid approach. Equivalent valid answers may exist.

## 01 · Stop metadata egress on one port

<p>Pod <code>metadata-client</code> in namespace <code>cks-net</code> (label <code>app=client</code>) can reach a node metadata service at <code>192.168.100.21</code> on ports <code>9055</code> and <code>9099</code>.</p>
<p>Create a CiliumNetworkPolicy named <code>metadata-deny</code> selecting those client Pods that:</p>
<ul><li>denies TCP egress to <code>192.168.100.21:9055</code>,</li><li>keeps TCP <code>9099</code> on that IP reachable, and</li><li>keeps cluster DNS working.</li></ul>
<p>Keep the existing Pod in place.</p>

### Apply the Cilium policy

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: cilium.io/v2
kind: CiliumNetworkPolicy
metadata:
  name: metadata-deny
  namespace: cks-net
spec:
  endpointSelector:
    matchLabels:
      app: client
  egress:
  - toCIDR: ["0.0.0.0/0"]
  - toEndpoints:
    - matchLabels:
        "k8s:io.kubernetes.pod.namespace": kube-system
    toPorts:
    - ports:
      - port: "53"
        protocol: UDP
      - port: "53"
        protocol: TCP
  egressDeny:
  - toCIDR: ["192.168.100.21/32"]
    toPorts:
    - ports:
      - port: "9055"
        protocol: TCP
EOF
```

---

## 02 · Terminate TLS at the Ingress

<p>Namespace <code>cks-tls</code> has Deployment and Service <code>hello</code> on port 80. Certificate and key for <code>secure.labs.local</code> are at <code>/opt/course/cks/02/tls.crt</code> and <code>tls.key</code>.</p>
<p>Create TLS Secret <code>hello-tls</code> in that namespace and Ingress <code>hello</code> (IngressClass <code>nginx</code>) for host <code>secure.labs.local</code> path <code>/</code> (Prefix) to Service <code>hello:80</code>. The TLS block must use the Secret. The HTTPS endpoint on NodePort <code>31443</code> must serve the page with a valid certificate for that hostname.</p>

### Create the TLS Secret and Ingress

```bash
kubectl create secret tls hello-tls -n cks-tls --cert=/opt/course/cks/02/tls.crt --key=/opt/course/cks/02/tls.key
cat <<'EOF' | kubectl apply -f -
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: hello
  namespace: cks-tls
spec:
  ingressClassName: nginx
  tls:
  - hosts: [secure.labs.local]
    secretName: hello-tls
  rules:
  - host: secure.labs.local
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: hello
            port:
              number: 80
EOF
curl -sk --resolve secure.labs.local:31443:127.0.0.1 https://secure.labs.local:31443/
```

---

## 03 · Capture a CIS kube-bench report

<p>Run <code>kube-bench</code> for the control-plane node and save its JSON report to <code>/opt/course/cks/03/kube-bench.json</code>.</p>
<p>The file must be valid JSON produced by kube-bench and include its summary/results. Do not change the benchmark or any cluster configuration.</p>

### Run and save the benchmark report

```bash
sudo mkdir -p /opt/course/cks/03 && sudo chmod 777 /opt/course/cks/03
sudo kube-bench run --json > /opt/course/cks/03/kube-bench.json
python3 - <<'EOF'
import json
r=json.load(open('/opt/course/cks/03/kube-bench.json'))
print(r.get('Summary'))
EOF
```

---

## 04 · Verify downloaded binaries before trust

<p>The vendor directory <code>/opt/course/cks/04</code> contains files <code>tool-a</code>, <code>tool-b</code> and a <code>SHA256SUMS</code> manifest. Verify both files against the manifest.</p>
<p>Write the filename of every checksum mismatch to <code>/opt/course/cks/04/mismatch.txt</code>, one filename per line. Do not trust or execute the binaries.</p>

### Check and report the mismatch

```bash
cd /opt/course/cks/04
sha256sum -c SHA256SUMS || true
echo tool-b > /opt/course/cks/04/mismatch.txt
```

---

## 05 · Scope a reporter to ConfigMaps only

<p>ServiceAccount <code>config-reporter</code> in namespace <code>cks-rbac</code> must read ConfigMaps but must not read Secrets.</p>
<p>Create Role <code>config-observer</code> in that namespace granting <code>get</code>, <code>list</code> on ConfigMaps and bind it to the ServiceAccount with RoleBinding <code>config-observer-binding</code>. Verify <code>kubectl auth can-i</code> as the ServiceAccount.</p>

### Create the scoped Role and RoleBinding

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata: {name: config-observer, namespace: cks-rbac}
rules:
- apiGroups: [""]
  resources: [configmaps]
  verbs: [get, list]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata: {name: config-observer-binding, namespace: cks-rbac}
subjects:
- kind: ServiceAccount
  name: config-reporter
  namespace: cks-rbac
roleRef:
  kind: Role
  name: config-observer
  apiGroup: rbac.authorization.k8s.io
EOF
```

---

## 06 · Stop auto-mounting service-account tokens

<p>In namespace <code>cks-accounts</code>:</p>
<ul><li>patch the default ServiceAccount so ServiceAccount tokens are not auto-mounted, and</li>
<li>create ServiceAccount <code>ci-runner</code> with the same automation-token setting disabled.</li></ul>
<p>Do not remove the ServiceAccounts—just change the setting.</p>

### Disable token automount

```bash
kubectl patch serviceaccount default -n cks-accounts -p '{"automountServiceAccountToken":false}'
cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: ServiceAccount
metadata: {name: ci-runner, namespace: cks-accounts}
automountServiceAccountToken: false
EOF
```

---

## 07 · Remove anonymous cluster-admin access

<p>A dangerous ClusterRoleBinding in this cluster gives unauthenticated requests cluster-admin access. Find and remove that binding.</p>
<p>Afterward, the request <code>kubectl auth can-i get secrets --as=system:anonymous</code> must answer <code>no</code>. Do not restrict legitimate cluster-admin or controller bindings.</p>

### Delete the anonymous cluster-admin binding

```bash
kubectl get clusterrolebinding -o json | python3 -c 'import json,sys; d=json.load(sys.stdin); [print(x["metadata"]["name"]) for x in d["items"] if any(s.get("name")=="system:anonymous" for s in x.get("subjects",[]))]'
kubectl delete clusterrolebinding anonymous-superuser
kubectl auth can-i get secrets --as=system:anonymous || true
```

---

## 08 · Confine a Pod with AppArmor

<p>The profile file <code>/opt/course/cks/08/meridian-readonly</code> denies file writes. Load it as the AppArmor profile <code>meridian-readonly</code> on the VM (it applies to the worker containers on the shared kernel).</p>
<p>Create Pod <code>apparmor-test</code> in namespace <code>cks-hardening</code>, using <code>busybox:1.36</code> with command <code>sleep 3600</code>, pinned to node <code>labs-worker-1</code>. Enable the profile through the <code>securityContext.appArmorProfile</code> API using type <code>Localhost</code> and localhostProfile <code>meridian-readonly</code>. The Pod must become Ready.</p>

### Load the profile and create the Pod

```bash
sudo apparmor_parser -r /opt/course/cks/08/meridian-readonly
cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata: {name: apparmor-test, namespace: cks-hardening}
spec:
  nodeSelector: {kubernetes.io/hostname: labs-worker-1}
  containers:
  - name: app
    image: busybox:1.36
    command: ["sleep", "3600"]
    securityContext:
      appArmorProfile:
        type: Localhost
        localhostProfile: meridian-readonly
EOF
kubectl wait --for=condition=Ready pod/apparmor-test -n cks-hardening --timeout=90s
```

---

## 09 · Seal a Pod with seccomp and a read-only root

<p>Create Pod <code>sealed-pod</code> in namespace <code>cks-runtime</code> with one container <code>app</code> using <code>busybox:1.36</code> and command <code>sleep 3600</code>.</p>
<p>Configure Pod <code>securityContext</code> with <code>runAsNonRoot: true</code>, <code>runAsUser: 20002</code> and seccomp profile <code>RuntimeDefault</code>. On the container set <code>allowPrivilegeEscalation: false</code>, <code>readOnlyRootFilesystem: true</code>, and drop ALL capabilities. It must be Running.</p>

### Create the restricted Pod

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata: {name: sealed-pod, namespace: cks-runtime}
spec:
  securityContext:
    runAsNonRoot: true
    runAsUser: 20002
    seccompProfile: {type: RuntimeDefault}
  containers:
  - name: app
    image: busybox:1.36
    command: ["sleep", "3600"]
    securityContext:
      allowPrivilegeEscalation: false
      readOnlyRootFilesystem: true
      seccompProfile: {type: RuntimeDefault}
      capabilities: {drop: [ALL]}
EOF
kubectl wait --for=condition=Ready pod/sealed-pod -n cks-runtime --timeout=90s
```

---

## 10 · Enforce restricted Pod Security in a namespace

<p>Namespace <code>cks-psa</code> currently runs without Pod Security enforcement. Label it so Pod Security Admission <b>enforces</b> the <code>restricted</code> profile (latest version).</p>
<p>Then create Deployment <code>restricted-app</code> with one replica and container <code>app</code> using <code>busybox:1.36</code> (<code>sleep 3600</code>) that complies with the restricted profile. It must be Ready after admission.</p>

### Label the namespace and create a compliant Deployment

```bash
kubectl label namespace cks-psa pod-security.kubernetes.io/enforce=restricted pod-security.kubernetes.io/enforce-version=latest --overwrite
kubectl patch namespace cks-psa --type=merge -p '{"metadata":{"labels":{"pod-security.kubernetes.io/audit":"restricted","pod-security.kubernetes.io/warn":"restricted"}}}'
cat <<'EOF' | kubectl apply -f -
apiVersion: apps/v1
kind: Deployment
metadata: {name: restricted-app, namespace: cks-psa}
spec:
  replicas: 1
  selector: {matchLabels: {app: restricted-app}}
  template:
    metadata: {labels: {app: restricted-app}}
    spec:
      securityContext:
        runAsNonRoot: true
        runAsUser: 20003
        seccompProfile: {type: RuntimeDefault}
      containers:
      - name: app
        image: busybox:1.36
        command: ["sleep", "3600"]
        securityContext:
          allowPrivilegeEscalation: false
          readOnlyRootFilesystem: true
          capabilities: {drop: [ALL]}
EOF
kubectl rollout status deployment/restricted-app -n cks-psa
```

---

## 11 · Run a Pod under the gVisor runtime

<p>The worker nodes have the <code>runsc</code> containerd runtime installed. Create RuntimeClass <code>gvisor</code> with handler <code>runsc</code>.</p>
<p>Create Pod <code>sandboxed-test</code> in namespace <code>cks-runtime</code>, image <code>busybox:1.36</code>, command <code>sleep 3600</code>, with <code>runtimeClassName: gvisor</code>, on <code>labs-worker-1</code>. It must be Running.</p>

### Create RuntimeClass and sandboxed Pod

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: node.k8s.io/v1
kind: RuntimeClass
metadata: {name: gvisor}
handler: runsc
---
apiVersion: v1
kind: Pod
metadata: {name: sandboxed-test, namespace: cks-runtime}
spec:
  nodeSelector: {kubernetes.io/hostname: labs-worker-1}
  runtimeClassName: gvisor
  containers:
  - name: app
    image: busybox:1.36
    command: ["sleep", "3600"]
EOF
kubectl wait --for=condition=Ready pod/sandboxed-test -n cks-runtime --timeout=120s
```

---

## 12 · Rotate a Secret and make it immutable

<p>Secret <code>merchant-key</code> in namespace <code>cks-secrets</code> currently contains key <code>API_TOKEN</code>. Replace that value with the exact token in <code>/opt/course/cks/12/new-token.txt</code>, then mark the Secret <code>immutable: true</code>.</p>
<p>Create Pod <code>token-client</code> in the same namespace using <code>busybox:1.36</code> and <code>sleep 3600</code>, exposing the Secret key as environment variable <code>API_TOKEN</code>. It must be Ready.</p>

### Rotate, lock, then consume the Secret

```bash
token=$(tr -d '\n' < /opt/course/cks/12/new-token.txt)
kubectl patch secret merchant-key -n cks-secrets --type=merge -p "$(python3 -c 'import json,sys,base64; print(json.dumps({"stringData":{"API_TOKEN":sys.argv[1]}}))' "$token")"
kubectl patch secret merchant-key -n cks-secrets --type=merge -p '{"immutable":true}'
cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata: {name: token-client, namespace: cks-secrets}
spec:
  containers:
  - name: app
    image: busybox:1.36
    command: ["sleep", "3600"]
    env:
    - name: API_TOKEN
      valueFrom: {secretKeyRef: {name: merchant-key, key: API_TOKEN}}
EOF
kubectl wait --for=condition=Ready pod/token-client -n cks-secrets --timeout=90s
```

---

## 13 · Scan a container image with Trivy

<p>Run a Trivy image vulnerability scan against <code>nginx:1.27-alpine</code> and save the JSON report as <code>/opt/course/cks/13/trivy.json</code>.</p>
<p>The report must include the artifact name and vulnerability results. Do not change the image or scan only locally cached metadata.</p>

### Scan and save the report

```bash
sudo mkdir -p /opt/course/cks/13 && sudo chmod 777 /opt/course/cks/13
sudo trivy image --format json --output /opt/course/cks/13/trivy.json nginx:1.27-alpine
python3 -c 'import json; d=json.load(open("/opt/course/cks/13/trivy.json")); print(d.get("ArtifactName"), len(d.get("Results",[])))'
```

---

## 14 · Harden an insecure workload manifest

<p>The manifest <code>/opt/course/cks/14/unsafe-pod.yaml</code> defines an unsafe Pod. Use static analysis (for example <code>trivy config</code>) to find its risks. Then write a hardened manifest to <code>/opt/course/cks/14/safe-pod.yaml</code> and apply the Pod as <code>safe-app</code> in namespace <code>cks-hardening</code>.</p>
<p>The hardened Pod must use <code>busybox:1.36</code> (no <code>:latest</code>), run as non-root UID <code>20004</code>, use the <code>RuntimeDefault</code> seccomp profile, disable privilege escalation, use a read-only root filesystem, and drop ALL capabilities. It must become Ready.</p>

### Write and apply the hardened Pod

```bash
cat > /opt/course/cks/14/safe-pod.yaml <<'EOF'
apiVersion: v1
kind: Pod
metadata: {name: safe-app, namespace: cks-hardening}
spec:
  securityContext:
    runAsNonRoot: true
    runAsUser: 20004
    seccompProfile: {type: RuntimeDefault}
  containers:
  - name: app
    image: busybox:1.36
    command: ["sleep", "3600"]
    securityContext:
      allowPrivilegeEscalation: false
      readOnlyRootFilesystem: true
      capabilities: {drop: [ALL]}
EOF
kubectl apply -f /opt/course/cks/14/safe-pod.yaml
kubectl wait --for=condition=Ready pod/safe-app -n cks-hardening --timeout=90s
```

---

## 15 · Trace a Secret access in the audit log

<p>The excerpt at <code>/opt/course/cks/15/audit-events.log</code> contains Kubernetes audit events. Identify the authenticated username responsible for reading Secret <code>customer-db</code> in namespace <code>finance</code>.</p>
<p>Write only that username to <code>/opt/course/cks/15/actor.txt</code>.</p>

### Inspect audit events and record the actor

```bash
python3 - <<'EOF'
import json
for line in open('/opt/course/cks/15/audit-events.log'):
    e=json.loads(line)
    ref=e.get('objectRef') or {}
    if e.get('verb')=='get' and ref.get('resource')=='secrets' and ref.get('name')=='customer-db':
        print(e.get('user',{}).get('username'))
EOF
# write the username you found to actor.txt
echo 'marisol.reyes@meridian.example' > /opt/course/cks/15/actor.txt
```

---

## 16 · Write a Falco rule for shadow-file writes

<p>Create an additional rule in <code>/etc/falco/falco_rules.local.yaml</code>; its name must be <code>Write Shadow File</code> and its priority <code>CRITICAL</code>.</p>
<p>Detect write attempts to <code>/etc/shadow</code> (consider open/openat variants and write flags). Include a useful output mentioning the file and user, and add tags including <code>filesystem</code> and <code>mitre_credential_access</code>. Use the file-based rule format already present in the local rules file.</p>

### Append the rule

```bash
sudo tee -a /etc/falco/falco_rules.local.yaml >/dev/null <<'EOF'
- rule: Write Shadow File
  desc: Detect write attempts to /etc/shadow
  condition: evt.is_open_write=true and fd.name=/etc/shadow
  output: "Shadow file write (user=%user.name file=%fd.name command=%proc.cmdline)"
  priority: CRITICAL
  tags: [filesystem, mitre_credential_access]
EOF
sudo falco --validate /etc/falco/falco_rules.local.yaml
```

---

## 17 · Deny privileged Pods through admission policy

<p>Create ValidatingAdmissionPolicy <code>no-privileged</code> and ValidatingAdmissionPolicyBinding <code>no-privileged-binding</code>. The policy must reject Pods that set <code>securityContext.privileged: true</code> on any container.</p>
<p>Only namespaces labelled <code>admission=enforce</code> must be matched (namespace <code>cks-admission</code> already has that label). Use <code>validationActions: [Deny]</code> and make the binding reference the policy. A normal Pod must still be admitted, while a privileged Pod must fail server-side admission.</p>

### Apply the validating admission policy and binding

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicy
metadata: {name: no-privileged}
spec:
  failurePolicy: Fail
  matchConstraints:
    resourceRules:
    - apiGroups: [""]
      apiVersions: [v1]
      operations: [CREATE, UPDATE]
      resources: [pods]
  validations:
  - expression: "!object.spec.containers.exists(c, has(c.securityContext) && has(c.securityContext.privileged) && c.securityContext.privileged)"
    message: privileged containers are not allowed
---
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicyBinding
metadata: {name: no-privileged-binding}
spec:
  policyName: no-privileged
  validationActions: [Deny]
  matchResources:
    namespaceSelector:
      matchLabels: {admission: enforce}
EOF
```

---
