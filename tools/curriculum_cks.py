"""Original CKS practice catalogue for K8s Learning Labs."""
from __future__ import annotations

META = {
    "name": "K8s Learning Labs — CKS",
    "source": "Original exercises for K8s Learning Labs, aligned to the public Linux Foundation CKS competencies (Kubernetes v1.37).",
    "clusterVersion": "v1.37.4",
    "total": 17,
    "timeLimitMinutes": 120,
}
SETUP = "Cluster Setup"
HARDEN = "Cluster Hardening"
SYS = "System Hardening"
MICRO = "Microservice Vulnerabilities"
SUPPLY = "Supply Chain Security"
MON = "Monitoring, Logging and Runtime Security"

SCENARIOS = [
{
 "id": 1, "title": "Stop metadata egress on one port", "category": SETUP, "instance": "labs-control",
 "domain": SETUP, "topics": ["CiliumNetworkPolicy", "metadata endpoint"],
 "docs": [{"title": "Cilium Network Policy", "url": "https://docs.cilium.io/en/stable/security/policy/"}, {"title": "Network Policies", "url": "https://kubernetes.io/docs/concepts/services-networking/network-policies/"}],
 "prompt": """<p>Pod <code>metadata-client</code> in namespace <code>cks-net</code> (label <code>app=client</code>) can reach a node metadata service at <code>192.168.100.21</code> on ports <code>9055</code> and <code>9099</code>.</p>
<p>Create a CiliumNetworkPolicy named <code>metadata-deny</code> selecting those client Pods that:</p>
<ul><li>denies TCP egress to <code>192.168.100.21:9055</code>,</li><li>keeps TCP <code>9099</code> on that IP reachable, and</li><li>keeps cluster DNS working.</li></ul>
<p>Keep the existing Pod in place.</p>""",
 "hints": ["CiliumNetworkPolicy uses <code>endpointSelector</code>, <code>egress</code> and <code>egressDeny</code>.", "An explicit allow for <code>0.0.0.0/0</code> plus an egressDeny for the one port provides the selective block."],
 "solution": [{"title": "Apply the Cilium policy", "text": "", "code": 'cat <<\'EOF\' | kubectl apply -f -\napiVersion: cilium.io/v2\nkind: CiliumNetworkPolicy\nmetadata:\n  name: metadata-deny\n  namespace: cks-net\nspec:\n  endpointSelector:\n    matchLabels:\n      app: client\n  egress:\n  - toCIDR: ["0.0.0.0/0"]\n  - toEndpoints:\n    - matchLabels:\n        "k8s:io.kubernetes.pod.namespace": kube-system\n    toPorts:\n    - ports:\n      - port: "53"\n        protocol: UDP\n      - port: "53"\n        protocol: TCP\n  egressDeny:\n  - toCIDR: ["192.168.100.21/32"]\n    toPorts:\n    - ports:\n      - port: "9055"\n        protocol: TCP\nEOF'}],
 "points": 1,
},
{
 "id": 2, "title": "Terminate TLS at the Ingress", "category": SETUP, "instance": "labs-control",
 "domain": SETUP, "topics": ["Ingress", "TLS"],
 "docs": [{"title": "TLS in Ingress", "url": "https://kubernetes.io/docs/concepts/services-networking/ingress/#tls"}, {"title": "Manage TLS Certificates in a Cluster", "url": "https://kubernetes.io/docs/tasks/tls/managing-tls-in-a-cluster/"}],
 "prompt": """<p>Namespace <code>cks-tls</code> has Deployment and Service <code>hello</code> on port 80. Certificate and key for <code>secure.labs.local</code> are at <code>/opt/course/cks/02/tls.crt</code> and <code>tls.key</code>.</p>
<p>Create TLS Secret <code>hello-tls</code> in that namespace and Ingress <code>hello</code> (IngressClass <code>nginx</code>) for host <code>secure.labs.local</code> path <code>/</code> (Prefix) to Service <code>hello:80</code>. The TLS block must use the Secret. The HTTPS endpoint on NodePort <code>31443</code> must serve the page with a valid certificate for that hostname.</p>""",
 "hints": ["<code>kubectl create secret tls hello-tls --cert=tls.crt --key=tls.key -n cks-tls</code>.", "Use <code>tls: [{hosts: [secure.labs.local], secretName: hello-tls}]</code> in the Ingress."],
 "solution": [{"title": "Create the TLS Secret and Ingress", "text": "", "code": "kubectl create secret tls hello-tls -n cks-tls --cert=/opt/course/cks/02/tls.crt --key=/opt/course/cks/02/tls.key\ncat <<'EOF' | kubectl apply -f -\napiVersion: networking.k8s.io/v1\nkind: Ingress\nmetadata:\n  name: hello\n  namespace: cks-tls\nspec:\n  ingressClassName: nginx\n  tls:\n  - hosts: [secure.labs.local]\n    secretName: hello-tls\n  rules:\n  - host: secure.labs.local\n    http:\n      paths:\n      - path: /\n        pathType: Prefix\n        backend:\n          service:\n            name: hello\n            port:\n              number: 80\nEOF\ncurl -sk --resolve secure.labs.local:31443:127.0.0.1 https://secure.labs.local:31443/"}],
 "points": 1,
},
{
 "id": 3, "title": "Capture a CIS kube-bench report", "category": SETUP, "instance": "labs-control",
 "domain": SETUP, "topics": ["CIS benchmark", "kube-bench", "kube-apiserver", "kubelet"],
 "docs": [{"title": "kube-bench", "url": "https://github.com/aquasecurity/kube-bench"}, {"title": "CIS Kubernetes Benchmark", "url": "https://www.cisecurity.org/benchmark/kubernetes"}],
 "prompt": """<p>Run <code>kube-bench</code> for the control-plane node and save its JSON report to <code>/opt/course/cks/03/kube-bench.json</code>.</p>
<p>The file must be valid JSON produced by kube-bench and include its summary/results. Do not change the benchmark or any cluster configuration.</p>""",
 "hints": ["kube-bench has a <code>--json</code> flag.", "Redirect stdout from <code>sudo kube-bench run --json</code>."],
 "solution": [{"title": "Run and save the benchmark report", "text": "", "code": "sudo mkdir -p /opt/course/cks/03 && sudo chmod 777 /opt/course/cks/03\nsudo kube-bench run --json > /opt/course/cks/03/kube-bench.json\npython3 - <<'EOF'\nimport json\nr=json.load(open('/opt/course/cks/03/kube-bench.json'))\nprint(r.get('Summary'))\nEOF"}],
 "points": 1,
},
{
 "id": 4, "title": "Verify downloaded binaries before trust", "category": SETUP, "instance": "labs-control",
 "domain": SETUP, "topics": ["supply chain", "checksums", "binary verification"],
 "docs": [{"title": "Kubernetes release artifacts and checksums", "url": "https://kubernetes.io/releases/download/"}, {"title": "sha256sum", "url": "https://www.gnu.org/software/coreutils/manual/html_node/sha2-utilities.html"}],
 "prompt": """<p>The vendor directory <code>/opt/course/cks/04</code> contains files <code>tool-a</code>, <code>tool-b</code> and a <code>SHA256SUMS</code> manifest. Verify both files against the manifest.</p>
<p>Write the filename of every checksum mismatch to <code>/opt/course/cks/04/mismatch.txt</code>, one filename per line. Do not trust or execute the binaries.</p>""",
 "hints": ["Use <code>cd /opt/course/cks/04 &amp;&amp; sha256sum -c SHA256SUMS</code>.", "Save only the filename from the FAILED lines; an empty result is not correct for this bundle."],
 "solution": [{"title": "Check and report the mismatch", "text": "", "code": "cd /opt/course/cks/04\nsha256sum -c SHA256SUMS || true\necho tool-b > /opt/course/cks/04/mismatch.txt"}],
 "points": 1,
},
{
 "id": 5, "title": "Scope a reporter to ConfigMaps only", "category": HARDEN, "instance": "labs-control",
 "domain": HARDEN, "topics": ["RBAC", "least privilege"],
 "docs": [{"title": "Using RBAC Authorization", "url": "https://kubernetes.io/docs/reference/access-authn-authz/rbac/"}],
 "prompt": """<p>ServiceAccount <code>config-reporter</code> in namespace <code>cks-rbac</code> must read ConfigMaps but must not read Secrets.</p>
<p>Create Role <code>config-observer</code> in that namespace granting <code>get</code>, <code>list</code> on ConfigMaps and bind it to the ServiceAccount with RoleBinding <code>config-observer-binding</code>. Verify <code>kubectl auth can-i</code> as the ServiceAccount.</p>""",
 "hints": ["The role rules need <code>apiGroups: [\"\"]</code> and <code>resources: [configmaps]</code>.", "Do not add wildcard verbs; the ServiceAccount must not list Secrets."],
 "solution": [{"title": "Create the scoped Role and RoleBinding", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: rbac.authorization.k8s.io/v1\nkind: Role\nmetadata: {name: config-observer, namespace: cks-rbac}\nrules:\n- apiGroups: [\"\"]\n  resources: [configmaps]\n  verbs: [get, list]\n---\napiVersion: rbac.authorization.k8s.io/v1\nkind: RoleBinding\nmetadata: {name: config-observer-binding, namespace: cks-rbac}\nsubjects:\n- kind: ServiceAccount\n  name: config-reporter\n  namespace: cks-rbac\nroleRef:\n  kind: Role\n  name: config-observer\n  apiGroup: rbac.authorization.k8s.io\nEOF"}],
 "points": 1,
},
{
 "id": 6, "title": "Stop auto-mounting service-account tokens", "category": HARDEN, "instance": "labs-control",
 "domain": HARDEN, "topics": ["ServiceAccount", "token automount"],
 "docs": [{"title": "Configure Service Accounts for Pods", "url": "https://kubernetes.io/docs/tasks/configure-pod-container/configure-service-account/"}],
 "prompt": """<p>In namespace <code>cks-accounts</code>:</p>
<ul><li>patch the default ServiceAccount so ServiceAccount tokens are not auto-mounted, and</li>
<li>create ServiceAccount <code>ci-runner</code> with the same automation-token setting disabled.</li></ul>
<p>Do not remove the ServiceAccounts—just change the setting.</p>""",
 "hints": ["The field is <code>automountServiceAccountToken</code> on the ServiceAccount object.", "<code>kubectl patch serviceaccount default -n cks-accounts -p '{\"automountServiceAccountToken\":false}'</code>."],
 "solution": [{"title": "Disable token automount", "text": "", "code": "kubectl patch serviceaccount default -n cks-accounts -p '{\"automountServiceAccountToken\":false}'\ncat <<'EOF' | kubectl apply -f -\napiVersion: v1\nkind: ServiceAccount\nmetadata: {name: ci-runner, namespace: cks-accounts}\nautomountServiceAccountToken: false\nEOF"}],
 "points": 1,
},
{
 "id": 7, "title": "Remove anonymous cluster-admin access", "category": HARDEN, "instance": "labs-control",
 "domain": HARDEN, "topics": ["RBAC", "API server access", "anonymous requests"],
 "docs": [{"title": "RBAC and anonymous access", "url": "https://kubernetes.io/docs/reference/access-authn-authz/rbac/"}, {"title": "Anonymous requests", "url": "https://kubernetes.io/docs/reference/access-authn-authz/authentication/#anonymous-authenticator-configuration"}],
 "prompt": """<p>A dangerous ClusterRoleBinding in this cluster gives unauthenticated requests cluster-admin access. Find and remove that binding.</p>
<p>Afterward, the request <code>kubectl auth can-i get secrets --as=system:anonymous</code> must answer <code>no</code>. Do not restrict legitimate cluster-admin or controller bindings.</p>""",
 "hints": ["Search cluster role bindings referring to <code>cluster-admin</code> or the subject <code>system:anonymous</code>.", "Remove only the mistaken binding, not the built-in cluster roles."],
 "solution": [{"title": "Delete the anonymous cluster-admin binding", "text": "", "code": "kubectl get clusterrolebinding -o json | python3 -c 'import json,sys; d=json.load(sys.stdin); [print(x[\"metadata\"][\"name\"]) for x in d[\"items\"] if any(s.get(\"name\")==\"system:anonymous\" for s in x.get(\"subjects\",[]))]'\nkubectl delete clusterrolebinding anonymous-superuser\nkubectl auth can-i get secrets --as=system:anonymous || true"}],
 "points": 1,
},
{
 "id": 8, "title": "Confine a Pod with AppArmor", "category": SYS, "instance": "labs-control",
 "domain": SYS, "topics": ["AppArmor", "kernel hardening"],
 "docs": [{"title": "Restrict a Container's Access to Resources with AppArmor", "url": "https://kubernetes.io/docs/tutorials/security/apparmor/"}, {"title": "AppArmor", "url": "https://wiki.ubuntu.com/AppArmor"}],
 "prompt": """<p>The profile file <code>/opt/course/cks/08/meridian-readonly</code> denies file writes. Load it as the AppArmor profile <code>meridian-readonly</code> on the VM (it applies to the worker containers on the shared kernel).</p>
<p>Create Pod <code>apparmor-test</code> in namespace <code>cks-hardening</code>, using <code>busybox:1.36</code> with command <code>sleep 3600</code>, pinned to node <code>labs-worker-1</code>. Enable the profile through the <code>securityContext.appArmorProfile</code> API using type <code>Localhost</code> and localhostProfile <code>meridian-readonly</code>. The Pod must become Ready.</p>""",
 "hints": ["Load the policy with <code>sudo apparmor_parser -r /opt/course/cks/08/meridian-readonly</code>, then check <code>sudo aa-status</code>.", "Kubernetes v1.37 uses <code>securityContext.appArmorProfile.type: Localhost</code>; the legacy annotation is also accepted by the validator."],
 "solution": [{"title": "Load the profile and create the Pod", "text": "", "code": "sudo apparmor_parser -r /opt/course/cks/08/meridian-readonly\ncat <<'EOF' | kubectl apply -f -\napiVersion: v1\nkind: Pod\nmetadata: {name: apparmor-test, namespace: cks-hardening}\nspec:\n  nodeSelector: {kubernetes.io/hostname: labs-worker-1}\n  containers:\n  - name: app\n    image: busybox:1.36\n    command: [\"sleep\", \"3600\"]\n    securityContext:\n      appArmorProfile:\n        type: Localhost\n        localhostProfile: meridian-readonly\nEOF\nkubectl wait --for=condition=Ready pod/apparmor-test -n cks-hardening --timeout=90s"}],
 "points": 1,
},
{
 "id": 9, "title": "Seal a Pod with seccomp and a read-only root", "category": SYS, "instance": "labs-control",
 "domain": SYS, "topics": ["seccomp", "SecurityContext", "immutable runtime"],
 "docs": [{"title": "Security Context", "url": "https://kubernetes.io/docs/tasks/configure-pod-container/security-context/"}, {"title": "Seccomp", "url": "https://kubernetes.io/docs/tutorials/security/seccomp/"}],
 "prompt": """<p>Create Pod <code>sealed-pod</code> in namespace <code>cks-runtime</code> with one container <code>app</code> using <code>busybox:1.36</code> and command <code>sleep 3600</code>.</p>
<p>Configure Pod <code>securityContext</code> with <code>runAsNonRoot: true</code>, <code>runAsUser: 20002</code> and seccomp profile <code>RuntimeDefault</code>. On the container set <code>allowPrivilegeEscalation: false</code>, <code>readOnlyRootFilesystem: true</code>, and drop ALL capabilities. It must be Running.</p>""",
 "hints": ["Set or inherit <code>seccompProfile</code> in a securityContext.", "<code>capabilities.drop: [\"ALL\"]</code> must be a list."],
 "solution": [{"title": "Create the restricted Pod", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: v1\nkind: Pod\nmetadata: {name: sealed-pod, namespace: cks-runtime}\nspec:\n  securityContext:\n    runAsNonRoot: true\n    runAsUser: 20002\n    seccompProfile: {type: RuntimeDefault}\n  containers:\n  - name: app\n    image: busybox:1.36\n    command: [\"sleep\", \"3600\"]\n    securityContext:\n      allowPrivilegeEscalation: false\n      readOnlyRootFilesystem: true\n      seccompProfile: {type: RuntimeDefault}\n      capabilities: {drop: [ALL]}\nEOF\nkubectl wait --for=condition=Ready pod/sealed-pod -n cks-runtime --timeout=90s"}],
 "points": 1,
},
{
 "id": 10, "title": "Enforce restricted Pod Security in a namespace", "category": MICRO, "instance": "labs-control",
 "domain": MICRO, "topics": ["Pod Security Standards", "Pod Security Admission"],
 "docs": [{"title": "Pod Security Standards", "url": "https://kubernetes.io/docs/concepts/security/pod-security-standards/"}, {"title": "Pod Security Admission", "url": "https://kubernetes.io/docs/concepts/security/pod-security-admission/"}],
 "prompt": """<p>Namespace <code>cks-psa</code> currently runs without Pod Security enforcement. Label it so Pod Security Admission <b>enforces</b> the <code>restricted</code> profile (latest version).</p>
<p>Then create Deployment <code>restricted-app</code> with one replica and container <code>app</code> using <code>busybox:1.36</code> (<code>sleep 3600</code>) that complies with the restricted profile. It must be Ready after admission.</p>""",
 "hints": ["Set <code>pod-security.kubernetes.io/enforce=restricted</code> on the Namespace.", "The restricted profile needs runAsNonRoot, seccomp RuntimeDefault, allowPrivilegeEscalation false and all capabilities dropped."],
 "solution": [{"title": "Label the namespace and create a compliant Deployment", "text": "", "code": "kubectl label namespace cks-psa pod-security.kubernetes.io/enforce=restricted pod-security.kubernetes.io/enforce-version=latest --overwrite\nkubectl patch namespace cks-psa --type=merge -p '{\"metadata\":{\"labels\":{\"pod-security.kubernetes.io/audit\":\"restricted\",\"pod-security.kubernetes.io/warn\":\"restricted\"}}}'\ncat <<'EOF' | kubectl apply -f -\napiVersion: apps/v1\nkind: Deployment\nmetadata: {name: restricted-app, namespace: cks-psa}\nspec:\n  replicas: 1\n  selector: {matchLabels: {app: restricted-app}}\n  template:\n    metadata: {labels: {app: restricted-app}}\n    spec:\n      securityContext:\n        runAsNonRoot: true\n        runAsUser: 20003\n        seccompProfile: {type: RuntimeDefault}\n      containers:\n      - name: app\n        image: busybox:1.36\n        command: [\"sleep\", \"3600\"]\n        securityContext:\n          allowPrivilegeEscalation: false\n          readOnlyRootFilesystem: true\n          capabilities: {drop: [ALL]}\nEOF\nkubectl rollout status deployment/restricted-app -n cks-psa"}],
 "points": 1,
},
{
 "id": 11, "title": "Run a Pod under the gVisor runtime", "category": MICRO, "instance": "labs-control",
 "domain": MICRO, "topics": ["RuntimeClass", "sandboxed containers", "gVisor"],
 "docs": [{"title": "Runtime Classes", "url": "https://kubernetes.io/docs/concepts/containers/runtime-class/"}, {"title": "gVisor", "url": "https://gvisor.dev/"}],
 "prompt": """<p>The worker nodes have the <code>runsc</code> containerd runtime installed. Create RuntimeClass <code>gvisor</code> with handler <code>runsc</code>.</p>
<p>Create Pod <code>sandboxed-test</code> in namespace <code>cks-runtime</code>, image <code>busybox:1.36</code>, command <code>sleep 3600</code>, with <code>runtimeClassName: gvisor</code>, on <code>labs-worker-1</code>. It must be Running.</p>""",
 "hints": ["<code>apiVersion: node.k8s.io/v1</code>, <code>kind: RuntimeClass</code>, <code>handler: runsc</code>.", "Pin with a <code>nodeSelector</code> on <code>kubernetes.io/hostname</code>."],
 "solution": [{"title": "Create RuntimeClass and sandboxed Pod", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: node.k8s.io/v1\nkind: RuntimeClass\nmetadata: {name: gvisor}\nhandler: runsc\n---\napiVersion: v1\nkind: Pod\nmetadata: {name: sandboxed-test, namespace: cks-runtime}\nspec:\n  nodeSelector: {kubernetes.io/hostname: labs-worker-1}\n  runtimeClassName: gvisor\n  containers:\n  - name: app\n    image: busybox:1.36\n    command: [\"sleep\", \"3600\"]\nEOF\nkubectl wait --for=condition=Ready pod/sandboxed-test -n cks-runtime --timeout=120s"}],
 "points": 1,
},
{
 "id": 12, "title": "Rotate a Secret and make it immutable", "category": MICRO, "instance": "labs-control",
 "domain": MICRO, "topics": ["Secrets", "workload configuration"],
 "docs": [{"title": "Secrets", "url": "https://kubernetes.io/docs/concepts/configuration/secret/"}, {"title": "Immutable Secrets", "url": "https://kubernetes.io/docs/concepts/configuration/secret/#immutable-secrets-and-configmaps"}],
 "prompt": """<p>Secret <code>merchant-key</code> in namespace <code>cks-secrets</code> currently contains key <code>API_TOKEN</code>. Replace that value with the exact token in <code>/opt/course/cks/12/new-token.txt</code>, then mark the Secret <code>immutable: true</code>.</p>
<p>Create Pod <code>token-client</code> in the same namespace using <code>busybox:1.36</code> and <code>sleep 3600</code>, exposing the Secret key as environment variable <code>API_TOKEN</code>. It must be Ready.</p>""",
 "hints": ["You must update the data before setting <code>immutable: true</code>.", "Use <code>env.valueFrom.secretKeyRef</code> or <code>envFrom</code>."],
 "solution": [{"title": "Rotate, lock, then consume the Secret", "text": "", "code": "token=$(tr -d '\\n' < /opt/course/cks/12/new-token.txt)\nkubectl patch secret merchant-key -n cks-secrets --type=merge -p \"$(python3 -c 'import json,sys,base64; print(json.dumps({\"stringData\":{\"API_TOKEN\":sys.argv[1]}}))' \"$token\")\"\nkubectl patch secret merchant-key -n cks-secrets --type=merge -p '{\"immutable\":true}'\ncat <<'EOF' | kubectl apply -f -\napiVersion: v1\nkind: Pod\nmetadata: {name: token-client, namespace: cks-secrets}\nspec:\n  containers:\n  - name: app\n    image: busybox:1.36\n    command: [\"sleep\", \"3600\"]\n    env:\n    - name: API_TOKEN\n      valueFrom: {secretKeyRef: {name: merchant-key, key: API_TOKEN}}\nEOF\nkubectl wait --for=condition=Ready pod/token-client -n cks-secrets --timeout=90s"}],
 "points": 1,
},
{
 "id": 13, "title": "Scan a container image with Trivy", "category": SUPPLY, "instance": "labs-control",
 "domain": SUPPLY, "topics": ["image scanning", "Trivy", "supply chain"],
 "docs": [{"title": "Trivy", "url": "https://trivy.dev/"}, {"title": "Kubernetes image security", "url": "https://kubernetes.io/docs/concepts/containers/images/"}],
 "prompt": """<p>Run a Trivy image vulnerability scan against <code>nginx:1.27-alpine</code> and save the JSON report as <code>/opt/course/cks/13/trivy.json</code>.</p>
<p>The report must include the artifact name and vulnerability results. Do not change the image or scan only locally cached metadata.</p>""",
 "hints": ["<code>sudo trivy image --format json --output ... nginx:1.27-alpine</code>.", "This may download the vulnerability database on first use; wait for it to complete."],
 "solution": [{"title": "Scan and save the report", "text": "", "code": "sudo mkdir -p /opt/course/cks/13 && sudo chmod 777 /opt/course/cks/13\nsudo trivy image --format json --output /opt/course/cks/13/trivy.json nginx:1.27-alpine\npython3 -c 'import json; d=json.load(open(\"/opt/course/cks/13/trivy.json\")); print(d.get(\"ArtifactName\"), len(d.get(\"Results\",[])))'"}],
 "points": 1,
},
{
 "id": 14, "title": "Harden an insecure workload manifest", "category": SUPPLY, "instance": "labs-control",
 "domain": SUPPLY, "topics": ["static analysis", "KubeLinter", "workload hardening"],
 "docs": [{"title": "Security Context", "url": "https://kubernetes.io/docs/tasks/configure-pod-container/security-context/"}, {"title": "Pod Security Standards", "url": "https://kubernetes.io/docs/concepts/security/pod-security-standards/"}],
 "prompt": """<p>The manifest <code>/opt/course/cks/14/unsafe-pod.yaml</code> defines an unsafe Pod. Use static analysis (for example <code>trivy config</code>) to find its risks. Then write a hardened manifest to <code>/opt/course/cks/14/safe-pod.yaml</code> and apply the Pod as <code>safe-app</code> in namespace <code>cks-hardening</code>.</p>
<p>The hardened Pod must use <code>busybox:1.36</code> (no <code>:latest</code>), run as non-root UID <code>20004</code>, use the <code>RuntimeDefault</code> seccomp profile, disable privilege escalation, use a read-only root filesystem, and drop ALL capabilities. It must become Ready.</p>""",
 "hints": ["Use the unsafe manifest only as a starting point; save the result as <code>safe-pod.yaml</code>.", "A restricted Pod needs both Pod-level and container-level securityContext fields."],
 "solution": [{"title": "Write and apply the hardened Pod", "text": "", "code": "cat > /opt/course/cks/14/safe-pod.yaml <<'EOF'\napiVersion: v1\nkind: Pod\nmetadata: {name: safe-app, namespace: cks-hardening}\nspec:\n  securityContext:\n    runAsNonRoot: true\n    runAsUser: 20004\n    seccompProfile: {type: RuntimeDefault}\n  containers:\n  - name: app\n    image: busybox:1.36\n    command: [\"sleep\", \"3600\"]\n    securityContext:\n      allowPrivilegeEscalation: false\n      readOnlyRootFilesystem: true\n      capabilities: {drop: [ALL]}\nEOF\nkubectl apply -f /opt/course/cks/14/safe-pod.yaml\nkubectl wait --for=condition=Ready pod/safe-app -n cks-hardening --timeout=90s"}],
 "points": 1,
},
{
 "id": 15, "title": "Trace a Secret access in the audit log", "category": MON, "instance": "labs-control",
 "domain": MON, "topics": ["audit logs", "access investigation"],
 "docs": [{"title": "Auditing", "url": "https://kubernetes.io/docs/tasks/debug/debug-cluster/audit/"}, {"title": "Audit log event schema", "url": "https://kubernetes.io/docs/reference/config-api/apiserver-audit.v1/"}],
 "prompt": """<p>The excerpt at <code>/opt/course/cks/15/audit-events.log</code> contains Kubernetes audit events. Identify the authenticated username responsible for reading Secret <code>customer-db</code> in namespace <code>finance</code>.</p>
<p>Write only that username to <code>/opt/course/cks/15/actor.txt</code>.</p>""",
 "hints": ["Read the log as JSON lines and look at <code>user.username</code>, <code>verb</code>, <code>objectRef</code>, <code>responseStatus</code>.", "Ignore failed attempts; use the request that actually retrieved the Secret."],
 "solution": [{"title": "Inspect audit events and record the actor", "text": "", "code": "python3 - <<'EOF'\nimport json\nfor line in open('/opt/course/cks/15/audit-events.log'):\n    e=json.loads(line)\n    ref=e.get('objectRef') or {}\n    if e.get('verb')=='get' and ref.get('resource')=='secrets' and ref.get('name')=='customer-db':\n        print(e.get('user',{}).get('username'))\nEOF\n# write the username you found to actor.txt\necho 'marisol.reyes@meridian.example' > /opt/course/cks/15/actor.txt"}],
 "points": 1,
},
{
 "id": 16, "title": "Write a Falco rule for shadow-file writes", "category": MON, "instance": "labs-control",
 "domain": MON, "topics": ["Falco", "runtime detection"],
 "docs": [{"title": "Falco rule syntax", "url": "https://falco.org/docs/concepts/rules/basic-elements/"}, {"title": "Falco reference", "url": "https://falco.org/docs/reference/rules/"}],
 "prompt": """<p>Create an additional rule in <code>/etc/falco/falco_rules.local.yaml</code>; its name must be <code>Write Shadow File</code> and its priority <code>CRITICAL</code>.</p>
<p>Detect write attempts to <code>/etc/shadow</code> (consider open/openat variants and write flags). Include a useful output mentioning the file and user, and add tags including <code>filesystem</code> and <code>mitre_credential_access</code>. Use the file-based rule format already present in the local rules file.</p>""",
 "hints": ["Falco's condition language includes <code>evt.is_open_write</code>, <code>fd.name</code>, <code>proc.uid</code> and <code>evt.type</code>.", "A local rules file is a YAML list; keep existing rules and append yours."],
 "solution": [{"title": "Append the rule", "text": "", "code": "sudo tee -a /etc/falco/falco_rules.local.yaml >/dev/null <<'EOF'\n- rule: Write Shadow File\n  desc: Detect write attempts to /etc/shadow\n  condition: evt.is_open_write=true and fd.name=/etc/shadow\n  output: \"Shadow file write (user=%user.name file=%fd.name command=%proc.cmdline)\"\n  priority: CRITICAL\n  tags: [filesystem, mitre_credential_access]\nEOF\nsudo falco --validate /etc/falco/falco_rules.local.yaml"}],
 "points": 1,
},
{
 "id": 17, "title": "Deny privileged Pods through admission policy", "category": MICRO, "instance": "labs-control",
 "domain": MICRO, "topics": ["admission control", "ValidatingAdmissionPolicy", "privileged containers"],
 "docs": [{"title": "Validating Admission Policy", "url": "https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/"}, {"title": "Pod Security Standards", "url": "https://kubernetes.io/docs/concepts/security/pod-security-standards/"}],
 "prompt": """<p>Create ValidatingAdmissionPolicy <code>no-privileged</code> and ValidatingAdmissionPolicyBinding <code>no-privileged-binding</code>. The policy must reject Pods that set <code>securityContext.privileged: true</code> on any container.</p>
<p>Only namespaces labelled <code>admission=enforce</code> must be matched (namespace <code>cks-admission</code> already has that label). Use <code>validationActions: [Deny]</code> and make the binding reference the policy. A normal Pod must still be admitted, while a privileged Pod must fail server-side admission.</p>""",
 "hints": ["<code>matchConstraints.resourceRules</code> should match v1 Pods for CREATE/UPDATE.", "Match the namespace using <code>matchResources.namespaceSelector.matchLabels</code>."],
 "solution": [{"title": "Apply the validating admission policy and binding", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: admissionregistration.k8s.io/v1\nkind: ValidatingAdmissionPolicy\nmetadata: {name: no-privileged}\nspec:\n  failurePolicy: Fail\n  matchConstraints:\n    resourceRules:\n    - apiGroups: [\"\"]\n      apiVersions: [v1]\n      operations: [CREATE, UPDATE]\n      resources: [pods]\n  validations:\n  - expression: \"!object.spec.containers.exists(c, has(c.securityContext) && has(c.securityContext.privileged) && c.securityContext.privileged)\"\n    message: privileged containers are not allowed\n---\napiVersion: admissionregistration.k8s.io/v1\nkind: ValidatingAdmissionPolicyBinding\nmetadata: {name: no-privileged-binding}\nspec:\n  policyName: no-privileged\n  validationActions: [Deny]\n  matchResources:\n    namespaceSelector:\n      matchLabels: {admission: enforce}\nEOF"}],
 "points": 1,
},
]
