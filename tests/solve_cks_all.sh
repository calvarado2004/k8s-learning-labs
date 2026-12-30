#!/usr/bin/env bash
# Reference answers for the 17 original CKS exercises.
set -Eeuo pipefail
say() { printf '\n\033[1;36m[%s]\033[0m %s\n' "$1" "$2"; }
say 01 "Stop metadata egress on one port"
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
say 02 "Terminate TLS at the Ingress"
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
say 03 "Capture a CIS kube-bench report"
sudo mkdir -p /opt/course/cks/03 && sudo chmod 777 /opt/course/cks/03
sudo kube-bench run --json > /opt/course/cks/03/kube-bench.json
python3 - <<'EOF'
import json
r=json.load(open('/opt/course/cks/03/kube-bench.json'))
print(r.get('Summary'))
EOF
say 04 "Verify downloaded binaries before trust"
cd /opt/course/cks/04
sha256sum -c SHA256SUMS || true
echo tool-b > /opt/course/cks/04/mismatch.txt
say 05 "Scope a reporter to ConfigMaps only"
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
say 06 "Stop auto-mounting service-account tokens"
kubectl patch serviceaccount default -n cks-accounts -p '{"automountServiceAccountToken":false}'
cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: ServiceAccount
metadata: {name: ci-runner, namespace: cks-accounts}
automountServiceAccountToken: false
EOF
say 07 "Remove anonymous cluster-admin access"
kubectl get clusterrolebinding -o json | python3 -c 'import json,sys; d=json.load(sys.stdin); [print(x["metadata"]["name"]) for x in d["items"] if any(s.get("name")=="system:anonymous" for s in x.get("subjects",[]))]'
kubectl delete clusterrolebinding anonymous-superuser
kubectl auth can-i get secrets --as=system:anonymous || true
say 08 "Confine a Pod with AppArmor"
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
say 09 "Seal a Pod with seccomp and a read-only root"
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
say 10 "Enforce restricted Pod Security in a namespace"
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
say 11 "Run a Pod under the gVisor runtime"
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
say 12 "Rotate a Secret and make it immutable"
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
say 13 "Scan a container image with Trivy"
sudo mkdir -p /opt/course/cks/13 && sudo chmod 777 /opt/course/cks/13
sudo trivy image --format json --output /opt/course/cks/13/trivy.json nginx:1.27-alpine
python3 -c 'import json; d=json.load(open("/opt/course/cks/13/trivy.json")); print(d.get("ArtifactName"), len(d.get("Results",[])))'
say 14 "Harden an insecure workload manifest"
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
say 15 "Trace a Secret access in the audit log"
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
say 16 "Write a Falco rule for shadow-file writes"
sudo tee -a /etc/falco/falco_rules.local.yaml >/dev/null <<'EOF'
- rule: Write Shadow File
  desc: Detect write attempts to /etc/shadow
  condition: evt.is_open_write=true and fd.name=/etc/shadow
  output: "Shadow file write (user=%user.name file=%fd.name command=%proc.cmdline)"
  priority: CRITICAL
  tags: [filesystem, mitre_credential_access]
EOF
sudo falco --validate /etc/falco/falco_rules.local.yaml
say 17 "Deny privileged Pods through admission policy"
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
