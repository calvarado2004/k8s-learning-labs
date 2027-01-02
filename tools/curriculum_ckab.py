"""Original CKA B practice catalogue for K8s Learning Labs.

Generated/maintained via tools/curriculum_ckab.py; 17 original exercises.
"""

META = {'clusterVersion': 'v1.37.4',
 'name': 'K8s Learning Labs — CKA B',
 'source': 'Original CKA B exercises for K8s Learning Labs, aligned to the public Linux Foundation '
           'CKA competencies (Kubernetes v1.37).',
 'timeLimitMinutes': 120,
 'total': 17}

SCENARIOS = [{'category': 'Storage',
  'docs': [{'title': 'Local Persistent Volumes', 'url': 'https://kubernetes.io/docs/concepts/storage/volumes/#local'}],
  'domain': 'Storage',
  'hints': ['A local PV needs a node affinity that names a hostname.',
            "The PV's nodeAffinity plus WaitForFirstConsumer decides where the Pod is scheduled."],
  'id': 1,
  'instance': 'labs-control',
  'points': 1,
  'prompt': '<p>Create a node-local PersistentVolume <code>job-archive</code>:</p>\n'
            '<ul><li>capacity <code>2Gi</code>, access mode <code>ReadWriteOnce</code>, reclaim policy '
            '<code>Retain</code>, storage class <code>archive</code>;</li>\n'
            '<li><code>local.path: /srv/ckab-archive</code>, with node affinity allowing only '
            '<code>labs-worker-1</code> (label <code>kubernetes.io/hostname</code>).</li></ul>\n'
            '<p>Then create PVC <code>job-archive-claim</code> in namespace <code>ckab-storage</code> (1Gi, '
            'ReadWriteOnce, class <code>archive</code>) and Pod <code>archive-writer</code> (busybox:1.36, command '
            '<code>sleep 3600</code>) mounting it at <code>/archive</code>. The claim must bind and the Pod must run '
            'on <code>labs-worker-1</code>. StorageClass <code>archive</code> exists and uses '
            '<code>WaitForFirstConsumer</code>.</p>',
  'solution': [{'code': "cat <<'EOF' | kubectl apply -f -\n"
                        'apiVersion: v1\n'
                        'kind: PersistentVolume\n'
                        'metadata:\n'
                        '  name: job-archive\n'
                        'spec:\n'
                        '  capacity: {storage: 2Gi}\n'
                        '  accessModes: [ReadWriteOnce]\n'
                        '  persistentVolumeReclaimPolicy: Retain\n'
                        '  storageClassName: archive\n'
                        '  local: {path: /srv/ckab-archive}\n'
                        '  nodeAffinity:\n'
                        '    required:\n'
                        '      nodeSelectorTerms:\n'
                        '      - matchExpressions:\n'
                        '        - key: kubernetes.io/hostname\n'
                        '          operator: In\n'
                        '          values: [labs-worker-1]\n'
                        '---\n'
                        'apiVersion: v1\n'
                        'kind: PersistentVolumeClaim\n'
                        'metadata: {name: job-archive-claim, namespace: ckab-storage}\n'
                        'spec:\n'
                        '  accessModes: [ReadWriteOnce]\n'
                        '  storageClassName: archive\n'
                        '  resources: {requests: {storage: 1Gi}}\n'
                        '---\n'
                        'apiVersion: v1\n'
                        'kind: Pod\n'
                        'metadata: {name: archive-writer, namespace: ckab-storage}\n'
                        'spec:\n'
                        '  containers:\n'
                        '  - name: writer\n'
                        '    image: busybox:1.36\n'
                        '    command: ["sh", "-c", "sleep 3600"]\n'
                        '    volumeMounts: [{name: archive, mountPath: /archive}]\n'
                        '  volumes:\n'
                        '  - name: archive\n'
                        '    persistentVolumeClaim: {claimName: job-archive-claim}\n'
                        'EOF\n'
                        "kubectl wait --for=jsonpath='{.status.phase}'=Bound pvc/job-archive-claim -n ckab-storage "
                        '--timeout=60s\n'
                        'kubectl wait --for=condition=Ready pod/archive-writer -n ckab-storage --timeout=120s',
                'text': '',
                'title': 'Create the PV, claim and Pod'}],
  'title': 'Pin a node-local archive volume to one worker',
  'topics': ['PersistentVolume', 'node affinity', 'local volumes']},
 {'category': 'Storage',
  'docs': [{'title': 'Persistent Volumes', 'url': 'https://kubernetes.io/docs/concepts/storage/persistent-volumes/'}],
  'domain': 'Storage',
  'hints': ["A PVC's storageClassName is immutable — delete and recreate the claim.",
            'Use <code>storageClassName: legacy</code> (and optionally volumeName legacy-store).'],
  'id': 2,
  'instance': 'labs-control',
  'points': 1,
  'prompt': '<p>PVC <code>legacy-claim</code> in namespace <code>ckab-storage</code> is Pending: it asks for storage '
            'class <code>standard</code>, which does not exist. PersistentVolume <code>legacy-store</code> (class '
            '<code>legacy</code>, 1Gi, ReadWriteOnce) is available and Deployment <code>legacy-app</code> already uses '
            'the claim at <code>/mnt/legacy</code>.</p>\n'
            '<p>Make <code>legacy-claim</code> bind to <code>legacy-store</code> and get <code>legacy-app</code> '
            "Ready. Keep the claim's name and namespace.</p>",
  'solution': [{'code': 'kubectl delete pvc legacy-claim -n ckab-storage\n'
                        "cat <<'EOF' | kubectl apply -f -\n"
                        'apiVersion: v1\n'
                        'kind: PersistentVolumeClaim\n'
                        'metadata: {name: legacy-claim, namespace: ckab-storage}\n'
                        'spec:\n'
                        '  accessModes: [ReadWriteOnce]\n'
                        '  storageClassName: legacy\n'
                        '  volumeName: legacy-store\n'
                        '  resources: {requests: {storage: 1Gi}}\n'
                        'EOF\n'
                        'kubectl rollout status deployment/legacy-app -n ckab-storage --timeout=120s',
                'text': '',
                'title': 'Recreate the claim with the right storage class'}],
  'title': 'Repair the legacy claim that cannot bind',
  'topics': ['PersistentVolumeClaim', 'storage classes', 'binding']},
 {'category': 'Cluster Architecture, Installation & Configuration',
  'docs': [{'title': 'Using RBAC Authorization',
            'url': 'https://kubernetes.io/docs/reference/access-authn-authz/rbac/'}],
  'domain': 'Cluster Architecture, Installation & Configuration',
  'hints': ['<code>kubectl create rolebinding dashboard-reader-view -n ckab-arch --clusterrole=view '
            '--serviceaccount=ckab-arch:dashboard-reader</code>',
            'A RoleBinding to a ClusterRole limits the permission to that namespace.'],
  'id': 3,
  'instance': 'labs-control',
  'points': 1,
  'prompt': '<p>ServiceAccount <code>dashboard-reader</code> exists in namespace <code>ckab-arch</code>. Bind it to '
            'the built-in ClusterRole <code>view</code> in that namespace only, using RoleBinding '
            '<code>dashboard-reader-view</code>.</p>\n'
            '<p>Verify it can list Pods in <code>ckab-arch</code> but cannot list Pods in '
            '<code>kube-system</code>.</p>',
  'solution': [{'code': 'kubectl create rolebinding dashboard-reader-view -n ckab-arch --clusterrole=view '
                        '--serviceaccount=ckab-arch:dashboard-reader\n'
                        'kubectl auth can-i list pods -n ckab-arch '
                        '--as=system:serviceaccount:ckab-arch:dashboard-reader\n'
                        'kubectl auth can-i list pods -n kube-system '
                        '--as=system:serviceaccount:ckab-arch:dashboard-reader || true',
                'text': '',
                'title': 'Create the namespace-scoped RoleBinding'}],
  'title': 'Bind a dashboard reader to the view ClusterRole',
  'topics': ['RBAC', 'RoleBinding', 'least privilege']},
 {'category': 'Cluster Architecture, Installation & Configuration',
  'docs': [{'title': 'Certificate Signing Requests',
            'url': 'https://kubernetes.io/docs/reference/access-authn-authz/certificate-signing-requests/'},
           {'title': 'Configure access to multiple clusters',
            'url': 'https://kubernetes.io/docs/tasks/access-application-cluster/configure-access-multiple-clusters/'}],
  'domain': 'Cluster Architecture, Installation & Configuration',
  'hints': ['<code>openssl req -new -newkey rsa:2048 -nodes -keyout auditor.key -out auditor.csr -subj '
            '"/CN=metrics-auditor/O=platform"</code>',
            'The CSR.spec.request is the base64 of the PEM CSR. After approval, base64-decode .status.certificate.'],
  'id': 4,
  'instance': 'labs-control',
  'points': 1,
  'prompt': '<p>Create a kubeconfig for user <code>metrics-auditor</code> (group <code>platform</code>) signed by this '
            "cluster's certificate authority:</p>\n"
            '<ol><li>Generate a private key and CSR, submit CertificateSigningRequest <code>metrics-auditor-csr</code> '
            'with signerName <code>kubernetes.io/kube-apiserver-client</code> and usages <code>client auth</code>, '
            'then approve it.</li>\n'
            '<li>Write a kubeconfig to <code>/course/ckab/04/metrics-auditor.kubeconfig</code> using the issued '
            'certificate.</li>\n'
            '<li>In namespace <code>ckab-arch</code>, grant the user read access to Pods via the built-in '
            '<code>view</code> ClusterRole (RoleBinding <code>metrics-auditor-view</code>).</li></ol>\n'
            '<p>With that kubeconfig, <code>metrics-auditor</code> must be able to list Pods in <code>ckab-arch</code> '
            'and must not be able to list Secrets there.</p>',
  'solution': [{'code': 'mkdir -p /course/ckab/04 && cd /course/ckab/04\n'
                        'kubectl delete csr metrics-auditor-csr --ignore-not-found\n'
                        'openssl req -new -newkey rsa:2048 -nodes -keyout metrics-auditor.key -out metrics-auditor.csr '
                        '-subj "/CN=metrics-auditor/O=platform"\n'
                        'REQ=$(base64 -w0 metrics-auditor.csr)\n'
                        'cat > csr.yaml <<EOF\n'
                        'apiVersion: certificates.k8s.io/v1\n'
                        'kind: CertificateSigningRequest\n'
                        'metadata:\n'
                        '  name: metrics-auditor-csr\n'
                        'spec:\n'
                        '  request: $REQ\n'
                        '  signerName: kubernetes.io/kube-apiserver-client\n'
                        '  usages: ["client auth"]\n'
                        'EOF\n'
                        'kubectl apply -f csr.yaml\n'
                        'kubectl certificate approve metrics-auditor-csr\n'
                        'for i in $(seq 1 30); do [ -n "$(kubectl get csr metrics-auditor-csr -o '
                        'jsonpath=\'{.status.certificate}\')" ] && break; sleep 1; done\n'
                        "kubectl get csr metrics-auditor-csr -o jsonpath='{.status.certificate}' | base64 -d > "
                        'metrics-auditor.crt\n'
                        'kubectl create rolebinding metrics-auditor-view -n ckab-arch --clusterrole=view '
                        '--user=metrics-auditor',
                'text': '',
                'title': 'Submit and approve the CSR'},
               {'code': 'cd /course/ckab/04\n'
                        "SERVER=$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')\n"
                        'CA=$(kubectl config view --raw --minify -o '
                        "jsonpath='{.clusters[0].cluster.certificate-authority-data}')\n"
                        'echo $CA | base64 -d > metrics-auditor-ca.crt\n'
                        'kubectl config --kubeconfig=metrics-auditor.kubeconfig set-cluster kubernetes '
                        '--server=$SERVER --certificate-authority=metrics-auditor-ca.crt --embed-certs=true\n'
                        'kubectl config --kubeconfig=metrics-auditor.kubeconfig set-credentials metrics-auditor '
                        '--client-certificate=metrics-auditor.crt --client-key=metrics-auditor.key --embed-certs=true\n'
                        'kubectl config --kubeconfig=metrics-auditor.kubeconfig set-context metrics-auditor '
                        '--cluster=kubernetes --user=metrics-auditor\n'
                        'kubectl config --kubeconfig=metrics-auditor.kubeconfig use-context metrics-auditor\n'
                        'kubectl --kubeconfig=metrics-auditor.kubeconfig get pods -n ckab-arch',
                'text': '',
                'title': 'Build the kubeconfig'}],
  'title': 'Issue a certificate and kubeconfig for metrics-auditor',
  'topics': ['certificate signing request', 'kubeconfig', 'RBAC']},
 {'category': 'Cluster Architecture, Installation & Configuration',
  'docs': [{'title': 'kubeadm token',
            'url': 'https://kubernetes.io/docs/reference/setup-tools/kubeadm/kubeadm-token/'}],
  'domain': 'Cluster Architecture, Installation & Configuration',
  'hints': ['<code>kubeadm token create --print-join-command --ttl 30m</code> prints a ready-to-use command.',
            'Redirect the output to the requested file.'],
  'id': 5,
  'instance': 'labs-control',
  'points': 1,
  'prompt': '<p>Create a kubeadm bootstrap token for a new worker and record the complete join command in '
            '<code>/course/ckab/05/join-command.txt</code>.</p>\n'
            '<ul><li>The token TTL must be about 30 minutes.</li>\n'
            '<li>The recorded command must be able to join a worker to this cluster and include the discovery CA '
            'hash.</li></ul>',
  'solution': [{'code': 'mkdir -p /course/ckab/05\n'
                        'kubeadm token create --print-join-command --ttl 30m > /course/ckab/05/join-command.txt\n'
                        'cat /course/ckab/05/join-command.txt',
                'text': '',
                'title': 'Create the token and save the command'}],
  'title': 'Mint a kubeadm join token and record the command',
  'topics': ['kubeadm', 'bootstrap tokens', 'cluster lifecycle']},
 {'category': 'Cluster Architecture, Installation & Configuration',
  'docs': [{'title': 'Kubelet configuration',
            'url': 'https://kubernetes.io/docs/reference/config-api/kubelet-config.v1beta1/'},
           {'title': 'Kubelet TLS bootstrapping',
            'url': 'https://kubernetes.io/docs/reference/access-authn-authz/kubelet-tls-bootstrapping/'}],
  'domain': 'Cluster Architecture, Installation & Configuration',
  'hints': ['Edit the file with sudo, then <code>sudo systemctl restart kubelet</code>.',
            'Check with <code>kubectl get node labs-control</code>.'],
  'id': 6,
  'instance': 'labs-control',
  'points': 1,
  'prompt': "<p>The control-plane node's kubelet is not configured to rotate its client certificates.</p>\n"
            '<p>Inspect <code>/var/lib/kubelet/config.yaml</code>, set <code>rotateCertificates: true</code>, and '
            'restart the kubelet so the setting takes effect. Keep the node Ready.</p>',
  'solution': [{'code': "sudo sed -i 's/rotateCertificates: false/rotateCertificates: true/' "
                        '/var/lib/kubelet/config.yaml\n'
                        'sudo systemctl restart kubelet\n'
                        'kubectl get node labs-control',
                'text': '',
                'title': 'Enable rotation and restart kubelet'}],
  'title': 'Turn on kubelet client certificate rotation',
  'topics': ['kubelet configuration', 'certificates', 'node lifecycle']},
 {'category': 'Cluster Architecture, Installation & Configuration',
  'docs': [{'title': 'Helm install', 'url': 'https://helm.sh/docs/helm/helm_install/'}],
  'domain': 'Cluster Architecture, Installation & Configuration',
  'hints': ['Use <code>helm upgrade --install clock /course/ckab/07/clock -n ckab-helm --create-namespace --set '
            'replicaCount=2 --set image.tag=1.31-alpine --wait</code>.'],
  'id': 7,
  'instance': 'labs-control',
  'points': 1,
  'prompt': '<p>The chart at <code>/course/ckab/07/clock</code> renders Deployment <code>clock</code> and Service '
            '<code>clock</code>.</p>\n'
            '<ul><li>Install it as release <code>clock</code> in namespace <code>ckab-helm</code> with '
            '<code>replicaCount=2</code> and image tag <code>1.31-alpine</code>.</li>\n'
            '<li>All replicas must be Ready.</li></ul>',
  'solution': [{'code': 'helm upgrade --install clock /course/ckab/07/clock -n ckab-helm --create-namespace --set '
                        'replicaCount=2 --set image.tag=1.31-alpine --wait --timeout 2m\n'
                        'kubectl rollout status deployment/clock -n ckab-helm --timeout=120s',
                'text': '',
                'title': 'Install the release'}],
  'title': 'Install the clock chart with Helm overrides',
  'topics': ['Helm', 'values', 'cluster components']},
 {'category': 'Troubleshooting',
  'docs': [{'title': 'Debug Pods', 'url': 'https://kubernetes.io/docs/tasks/debug/debug-application/debug-pods/'},
           {'title': 'Configure a Pod to use a ConfigMap',
            'url': 'https://kubernetes.io/docs/tasks/configure-pod-container/configure-pod-configmap/'}],
  'domain': 'Troubleshooting',
  'hints': ['<code>kubectl describe pod</code> shows the missing key.',
            "Patch the container env's <code>configMapKeyRef.key</code> to LEDGER_DSN."],
  'id': 8,
  'instance': 'labs-control',
  'points': 1,
  'prompt': '<p>Deployment <code>ledger-api</code> in namespace <code>ckab-trouble</code> never becomes Ready: its '
            'container refers to a ConfigMap key that does not exist. ConfigMap <code>ledger-config</code> '
            'exists.</p>\n'
            '<p>Inspect the Pod events, then repair the Deployment so the environment variable <code>DSN</code> reads '
            "the ConfigMap's <code>LEDGER_DSN</code> key. The Deployment must become Ready.</p>",
  'solution': [{'code': 'kubectl patch deployment ledger-api -n ckab-trouble --type=json '
                        '-p=\'[{"op":"replace","path":"/spec/template/spec/containers/0/env/0/valueFrom/configMapKeyRef/key","value":"LEDGER_DSN"}]\'\n'
                        'kubectl rollout status deployment/ledger-api -n ckab-trouble --timeout=120s',
                'text': '',
                'title': 'Fix the configMapKeyRef'}],
  'title': "Repair the ledger Deployment's ConfigMap key",
  'topics': ['debugging', 'ConfigMaps', 'events']},
 {'category': 'Troubleshooting',
  'docs': [{'title': 'Debug Services',
            'url': 'https://kubernetes.io/docs/tasks/debug/debug-application/debug-service/'}],
  'domain': 'Troubleshooting',
  'hints': ['Compare <code>kubectl get endpoints inventory -n ckab-trouble</code> with the Pod labels.',
            '<code>kubectl get service inventory -n ckab-trouble -o yaml</code> shows the selector.'],
  'id': 9,
  'instance': 'labs-control',
  'points': 1,
  'prompt': '<p>Deployment <code>inventory</code> runs in namespace <code>ckab-trouble</code>, and Service '
            '<code>inventory</code> exists, but the Service has no Endpoints. Requests from the <code>client</code> '
            'Deployment to <code>inventory.ckab-trouble.svc.cluster.local</code> fail.</p>\n'
            '<p>Find the mismatch and fix Service <code>inventory</code> so the client can reach it.</p>',
  'solution': [{'code': 'kubectl patch service inventory -n ckab-trouble --type=merge -p '
                        '\'{"spec":{"selector":{"app":"inventory"}}}\'\n'
                        'kubectl get endpoints inventory -n ckab-trouble\n'
                        'kubectl exec deployment/client -n ckab-trouble -- wget -q -T 3 -O - '
                        'http://inventory.ckab-trouble.svc.cluster.local/ | head -3',
                'text': '',
                'title': 'Fix the Service selector'}],
  'title': 'Repair the inventory Service selector',
  'topics': ['Services', 'endpoints', 'troubleshooting']},
 {'category': 'Troubleshooting',
  'docs': [{'title': 'Assign CPU, memory and storage resources',
            'url': 'https://kubernetes.io/docs/tasks/configure-pod-container/assign-cpu-resource/'},
           {'title': 'Debug Pods', 'url': 'https://kubernetes.io/docs/tasks/debug/debug-application/debug-pods/'}],
  'domain': 'Troubleshooting',
  'hints': ['<code>kubectl describe pod -l app=report-jobs -n ckab-trouble</code> shows the FailedScheduling message.',
            'Lower <code>spec.template.spec.containers[0].resources.requests.cpu</code>.'],
  'id': 10,
  'instance': 'labs-control',
  'points': 1,
  'prompt': '<p>Deployment <code>report-jobs</code> in namespace <code>ckab-trouble</code> stays Pending.</p>\n'
            "<p>Find the scheduler's reason and fix the Deployment so it schedules and becomes Ready. Keep container "
            "<code>worker</code>'s CPU request at or below <code>500m</code>.</p>",
  'solution': [{'code': 'kubectl patch deployment report-jobs -n ckab-trouble --type=json '
                        '-p=\'[{"op":"replace","path":"/spec/template/spec/containers/0/resources/requests/cpu","value":"250m"}]\'\n'
                        'kubectl rollout status deployment/report-jobs -n ckab-trouble --timeout=120s',
                'text': '',
                'title': 'Lower the CPU request'}],
  'title': 'Right-size the report-jobs request to get it scheduled',
  'topics': ['scheduling', 'resource requests', 'troubleshooting']},
 {'category': 'Troubleshooting',
  'docs': [{'title': 'Configure a Pod to use a ConfigMap',
            'url': 'https://kubernetes.io/docs/tasks/configure-pod-container/configure-pod-configmap/'}],
  'domain': 'Troubleshooting',
  'hints': ['<code>kubectl create configmap docs-site-config -n ckab-trouble '
            '--from-file=index.html=/course/ckab/11/index.html</code>.',
            'Then <code>kubectl rollout status deployment/docs-site -n ckab-trouble</code>.'],
  'id': 11,
  'instance': 'labs-control',
  'points': 1,
  'prompt': '<p>Deployment <code>docs-site</code> in namespace <code>ckab-trouble</code> is stuck in ContainerCreating '
            'because ConfigMap <code>docs-site-config</code> does not exist. Its Pod template mounts that ConfigMap at '
            '<code>/usr/share/nginx/html</code> and expects the key <code>index.html</code>.</p>\n'
            '<p>The file <code>/course/ckab/11/index.html</code> holds the page. Create the ConfigMap with key '
            '<code>index.html</code> containing that file and wait for the Deployment.</p>',
  'solution': [{'code': 'kubectl create configmap docs-site-config -n ckab-trouble '
                        '--from-file=index.html=/course/ckab/11/index.html --dry-run=client -o yaml | kubectl apply -f '
                        '-\n'
                        'kubectl rollout status deployment/docs-site -n ckab-trouble --timeout=120s',
                'text': '',
                'title': 'Create the missing ConfigMap'}],
  'title': 'Create the docs-site ConfigMap the Deployment needs',
  'topics': ['ConfigMaps', 'volumes', 'troubleshooting']},
 {'category': 'Workloads & Scheduling',
  'docs': [{'title': 'Pod affinity and anti-affinity',
            'url': 'https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/#affinity-and-anti-affinity'}],
  'domain': 'Workloads & Scheduling',
  'hints': ['<code>requiredDuringSchedulingIgnoredDuringExecution</code> contains a term with <code>topologyKey: '
            'kubernetes.io/hostname</code>.',
            'Check <code>kubectl get pod -l app=spread-api -o wide</code>.'],
  'id': 12,
  'instance': 'labs-control',
  'points': 1,
  'prompt': '<p>Create Deployment <code>spread-api</code> in namespace <code>ckab-sched</code>:</p>\n'
            '<ul><li><code>2</code> replicas, container <code>app</code> using <code>busybox:1.36</code> with command '
            '<code>sleep 3600</code>, labels <code>app: spread-api</code>;</li>\n'
            '<li>a required pod anti-affinity with topology key <code>kubernetes.io/hostname</code> and label selector '
            '<code>app: spread-api</code>, so the replicas land on different nodes.</li></ul>\n'
            '<p>Both Pods must be Ready on different nodes.</p>',
  'solution': [{'code': "cat <<'EOF' | kubectl apply -f -\n"
                        'apiVersion: apps/v1\n'
                        'kind: Deployment\n'
                        'metadata: {name: spread-api, namespace: ckab-sched}\n'
                        'spec:\n'
                        '  replicas: 2\n'
                        '  selector: {matchLabels: {app: spread-api}}\n'
                        '  template:\n'
                        '    metadata: {labels: {app: spread-api}}\n'
                        '    spec:\n'
                        '      affinity:\n'
                        '        podAntiAffinity:\n'
                        '          requiredDuringSchedulingIgnoredDuringExecution:\n'
                        '          - labelSelector:\n'
                        '              matchLabels: {app: spread-api}\n'
                        '            topologyKey: kubernetes.io/hostname\n'
                        '      containers:\n'
                        '      - name: app\n'
                        '        image: busybox:1.36\n'
                        '        command: ["sh", "-c", "sleep 3600"]\n'
                        'EOF\n'
                        'kubectl rollout status deployment/spread-api -n ckab-sched --timeout=120s',
                'text': '',
                'title': 'Create the anti-affine Deployment'}],
  'title': 'Spread two replicas with pod anti-affinity',
  'topics': ['pod anti-affinity', 'scheduling']},
 {'category': 'Workloads & Scheduling',
  'docs': [{'title': 'Taints and Tolerations',
            'url': 'https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/'}],
  'domain': 'Workloads & Scheduling',
  'hints': ['<code>kubectl taint nodes labs-worker-2 dedicated=ingest:NoSchedule</code>',
            'Add a matching toleration and a nodeSelector for <code>kubernetes.io/hostname: labs-worker-2</code>.'],
  'id': 13,
  'instance': 'labs-control',
  'points': 1,
  'prompt': '<p>Add the taint <code>dedicated=ingest:NoSchedule</code> to node <code>labs-worker-2</code>.</p>\n'
            '<p>Then update Deployment <code>ingest</code> in namespace <code>ckab-sched</code> so its Pods tolerate '
            'that taint and are scheduled on <code>labs-worker-2</code>. The Deployment must become Ready.</p>',
  'solution': [{'code': 'kubectl taint nodes labs-worker-2 dedicated=ingest:NoSchedule --overwrite\n'
                        'kubectl patch deployment ingest -n ckab-sched --type=json '
                        '-p=\'[{"op":"add","path":"/spec/template/spec/tolerations","value":[{"key":"dedicated","operator":"Equal","value":"ingest","effect":"NoSchedule"}]},{"op":"add","path":"/spec/template/spec/nodeSelector","value":{"kubernetes.io/hostname":"labs-worker-2"}}]\'\n'
                        'kubectl rollout status deployment/ingest -n ckab-sched --timeout=120s',
                'text': '',
                'title': 'Add the taint and toleration'}],
  'title': 'Taint worker-2 and tolerate it for the ingest Deployment',
  'topics': ['taints and tolerations', 'scheduling']},
 {'category': 'Workloads & Scheduling',
  'docs': [{'title': 'Pod Priority and Preemption',
            'url': 'https://kubernetes.io/docs/concepts/scheduling-eviction/pod-priority-preemption/'}],
  'domain': 'Workloads & Scheduling',
  'hints': ['<code>apiVersion: scheduling.k8s.io/v1</code>, <code>kind: PriorityClass</code>.',
            'Refer to it from <code>spec.template.spec.priorityClassName</code>.'],
  'id': 14,
  'instance': 'labs-control',
  'points': 1,
  'prompt': '<p>Create PriorityClass <code>critical-batch</code> with value <code>100000</code>, '
            '<code>preemptionPolicy: Never</code> and <code>globalDefault: false</code>.</p>\n'
            '<p>Create Deployment <code>batch-critical</code> in namespace <code>ckab-sched</code>: one replica, '
            'container <code>worker</code>, image <code>busybox:1.36</code>, command <code>sleep 3600</code>, '
            '<code>priorityClassName: critical-batch</code>. It must become Ready.</p>',
  'solution': [{'code': "cat <<'EOF' | kubectl apply -f -\n"
                        'apiVersion: scheduling.k8s.io/v1\n'
                        'kind: PriorityClass\n'
                        'metadata: {name: critical-batch}\n'
                        'value: 100000\n'
                        'preemptionPolicy: Never\n'
                        'globalDefault: false\n'
                        'description: "CKAD CKA B critical batch work"\n'
                        '---\n'
                        'apiVersion: apps/v1\n'
                        'kind: Deployment\n'
                        'metadata: {name: batch-critical, namespace: ckab-sched}\n'
                        'spec:\n'
                        '  replicas: 1\n'
                        '  selector: {matchLabels: {app: batch-critical}}\n'
                        '  template:\n'
                        '    metadata: {labels: {app: batch-critical}}\n'
                        '    spec:\n'
                        '      priorityClassName: critical-batch\n'
                        '      containers:\n'
                        '      - name: worker\n'
                        '        image: busybox:1.36\n'
                        '        command: ["sh", "-c", "sleep 3600"]\n'
                        'EOF\n'
                        'kubectl rollout status deployment/batch-critical -n ckab-sched --timeout=120s',
                'text': '',
                'title': 'Create the PriorityClass and Deployment'}],
  'title': 'Give the critical batch a PriorityClass',
  'topics': ['PriorityClass', 'scheduling', 'preemption']},
 {'category': 'Services & Networking',
  'docs': [{'title': 'Customizing DNS Service',
            'url': 'https://kubernetes.io/docs/tasks/administer-cluster/dns-custom-nameservers/'},
           {'title': 'Using CoreDNS for service discovery',
            'url': 'https://kubernetes.io/docs/tasks/administer-cluster/coredns/'}],
  'domain': 'Services & Networking',
  'hints': ['Read <code>kubectl -n kube-system get configmap coredns -o yaml</code>; Corefile is YAML-safe to edit.',
            'Add the line <code>10.20.30.40 legacy.internal</code> inside the <code>hosts {</code> block, then apply '
            'the ConfigMap.'],
  'id': 15,
  'instance': 'labs-control',
  'points': 1,
  'prompt': '<p>Add a host entry to the cluster CoreDNS so Pods resolve <code>legacy.internal</code> to '
            '<code>10.20.30.40</code>.</p>\n'
            '<p>Use the existing <code>hosts</code> block in the <code>coredns</code> ConfigMap in namespace '
            '<code>kube-system</code>. Do not break existing cluster DNS (for example <code>registry.labs.local</code> '
            'must still resolve). Verify with a Pod lookup.</p>',
  'solution': [{'code': 'kubectl -n kube-system get configmap coredns -o json > /tmp/coredns.json\n'
                        "python3 - <<'PY'\n"
                        'import json\n'
                        "p='/tmp/coredns.json'; d=json.load(open(p)); c=d['data']['Corefile']\n"
                        "if 'legacy.internal' not in c:\n"
                        "    c=c.replace('hosts {', 'hosts {\\n            10.20.30.40 legacy.internal', 1)\n"
                        "d['data']['Corefile']=c\n"
                        "json.dump(d, open(p,'w'))\n"
                        'PY\n'
                        'kubectl apply -f /tmp/coredns.json\n'
                        'kubectl -n kube-system rollout restart deployment/coredns\n'
                        'kubectl -n kube-system rollout status deployment/coredns --timeout=120s\n'
                        'kubectl exec deployment/client -n ckab-trouble -- nslookup legacy.internal || true',
                'text': '',
                'title': 'Patch the Corefile hosts block'}],
  'title': 'Add a custom hosts entry to CoreDNS',
  'topics': ['CoreDNS', 'DNS', 'ConfigMaps']},
 {'category': 'Services & Networking',
  'docs': [{'title': 'Service types',
            'url': 'https://kubernetes.io/docs/concepts/services-networking/service/#type-nodeport'}],
  'domain': 'Services & Networking',
  'hints': ['<code>kubectl expose deployment edge-web -n ckab-net --type=NodePort --port=80 --target-port=80 '
            '--name=edge-web</code> then set nodePort 30123.'],
  'id': 16,
  'instance': 'labs-control',
  'points': 1,
  'prompt': '<p>Deployment <code>edge-web</code> (nginx, port 80) runs in namespace <code>ckab-net</code>.</p>\n'
            '<p>Create Service <code>edge-web</code> of type <code>NodePort</code> in that namespace: port '
            '<code>80</code>, targetPort <code>80</code>, nodePort <code>30123</code>. Requests to '
            '<code>http://127.0.0.1:30123/</code> from this node must succeed.</p>',
  'solution': [{'code': "cat <<'EOF' | kubectl apply -f -\n"
                        'apiVersion: v1\n'
                        'kind: Service\n'
                        'metadata: {name: edge-web, namespace: ckab-net}\n'
                        'spec:\n'
                        '  type: NodePort\n'
                        '  selector: {app: edge-web}\n'
                        '  ports:\n'
                        '  - name: http\n'
                        '    port: 80\n'
                        '    targetPort: 80\n'
                        '    nodePort: 30123\n'
                        'EOF\n'
                        "curl -s -o /dev/null -w '%{http_code}\\n' http://127.0.0.1:30123/ || true",
                'text': '',
                'title': 'Create the NodePort Service'}],
  'title': 'Expose edge-web on a NodePort',
  'topics': ['Services', 'NodePort']},
 {'category': 'Services & Networking',
  'docs': [{'title': 'Network Policies',
            'url': 'https://kubernetes.io/docs/concepts/services-networking/network-policies/'}],
  'domain': 'Services & Networking',
  'hints': ['Use <code>policyTypes: ["Ingress"]</code> and one rule with a <code>from</code> entry containing '
            '<code>namespaceSelector.matchLabels</code>.',
            'No podSelector is needed inside the namespaceSelector to allow all Pods in those namespaces.'],
  'id': 17,
  'instance': 'labs-control',
  'points': 1,
  'prompt': '<p>In namespace <code>ckab-net</code>, Deployment <code>api</code> and Service <code>api</code> (port 80) '
            'are running. A client exists in namespace <code>ckab-client</code>, which has the label '
            '<code>access=allowed</code>; another client is in <code>ckab-net</code> itself.</p>\n'
            '<p>Create NetworkPolicy <code>api-from-allowed</code> in <code>ckab-net</code> that selects Pods with '
            '<code>app=api</code> and allows Ingress on TCP port <code>80</code> only from Pods in namespaces labelled '
            '<code>access=allowed</code>. Traffic from the client in <code>ckab-net</code> must be blocked.</p>',
  'solution': [{'code': "cat <<'EOF' | kubectl apply -f -\n"
                        'apiVersion: networking.k8s.io/v1\n'
                        'kind: NetworkPolicy\n'
                        'metadata: {name: api-from-allowed, namespace: ckab-net}\n'
                        'spec:\n'
                        '  podSelector: {matchLabels: {app: api}}\n'
                        '  policyTypes: ["Ingress"]\n'
                        '  ingress:\n'
                        '  - from:\n'
                        '    - namespaceSelector:\n'
                        '        matchLabels: {access: allowed}\n'
                        '    ports:\n'
                        '    - protocol: TCP\n'
                        '      port: 80\n'
                        'EOF\n'
                        'kubectl exec deployment/allowed-client -n ckab-client -- wget -q -T 3 -O - '
                        'http://api.ckab-net.svc.cluster.local/ | head -2',
                'text': '',
                'title': 'Create the namespace-scoped ingress policy'}],
  'title': 'Admit only a labelled namespace to the API Service',
  'topics': ['NetworkPolicy', 'namespaceSelector']}]
