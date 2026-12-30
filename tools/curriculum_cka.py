"""Original CKA practice catalogue for K8s Learning Labs."""
from __future__ import annotations

META = {
    "name": "K8s Learning Labs — CKA",
    "source": "Original exercises for K8s Learning Labs, aligned to the public Linux Foundation CKA competencies (Kubernetes v1.37).",
    "clusterVersion": "v1.37.4",
    "total": 17,
    "timeLimitMinutes": 120,
}
TROUBLE = "Troubleshooting"
ARCH = "Cluster Architecture, Installation & Configuration"
WORK = "Workloads & Scheduling"
NET = "Services & Networking"
STO = "Storage"

SCENARIOS = [
{
 "id": 1, "title": "Delegate Pod inventory to a ServiceAccount", "category": ARCH, "instance": "labs-control",
 "domain": ARCH, "topics": ["RBAC", "serviceaccounts"],
 "docs": [{"title": "Using RBAC Authorization", "url": "https://kubernetes.io/docs/reference/access-authn-authz/rbac/"}],
 "prompt": """<p>ServiceAccount <code>inventory-bot</code> exists in namespace <code>cka-access</code>. It only needs to inspect Pods in that namespace.</p>
<p>Create Role <code>pod-inventory</code> and RoleBinding <code>inventory-bot-binding</code> so the ServiceAccount can <code>get</code>, <code>list</code> and <code>watch</code> Pods in <code>cka-access</code>. It must not be able to delete Pods.</p>""",
 "hints": ["The Role and RoleBinding live in <code>cka-access</code>.", "A RoleBinding can bind to a ServiceAccount with <code>subjects[].name</code>, <code>namespace</code> and <code>kind: ServiceAccount</code>."],
 "solution": [{"title": "Grant read-only Pod access", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: rbac.authorization.k8s.io/v1\nkind: Role\nmetadata: {name: pod-inventory, namespace: cka-access}\nrules:\n- apiGroups: [\"\"]\n  resources: [pods]\n  verbs: [get, list, watch]\n---\napiVersion: rbac.authorization.k8s.io/v1\nkind: RoleBinding\nmetadata: {name: inventory-bot-binding, namespace: cka-access}\nsubjects:\n- kind: ServiceAccount\n  name: inventory-bot\n  namespace: cka-access\nroleRef:\n  kind: Role\n  name: pod-inventory\n  apiGroup: rbac.authorization.k8s.io\nEOF\nkubectl auth can-i list pods -n cka-access --as=system:serviceaccount:cka-access:inventory-bot"}],
 "points": 1,
},
{
 "id": 2, "title": "Give a group read-only node visibility", "category": ARCH, "instance": "labs-control",
 "domain": ARCH, "topics": ["RBAC", "ClusterRole"],
 "docs": [{"title": "RBAC cluster roles", "url": "https://kubernetes.io/docs/reference/access-authn-authz/rbac/#role-and-clusterrole"}],
 "prompt": """<p>Members of group <code>platform:viewers</code> need read-only access to Nodes across the cluster.</p>
<p>Create ClusterRole <code>node-inventory</code> allowing <code>get</code>, <code>list</code> and <code>watch</code> on Nodes only, then bind it to group <code>platform:viewers</code> with ClusterRoleBinding <code>platform-node-viewers</code>. They must not be able to update or delete Nodes.</p>""",
 "hints": ["Use <code>apiGroups: [\"\"]</code> and <code>resources: [nodes]</code>.", "The subject for a group is <code>kind: Group</code>, <code>name: platform:viewers</code>."],
 "solution": [{"title": "Create the ClusterRole and binding", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: rbac.authorization.k8s.io/v1\nkind: ClusterRole\nmetadata: {name: node-inventory}\nrules:\n- apiGroups: [\"\"]\n  resources: [nodes]\n  verbs: [get, list, watch]\n---\napiVersion: rbac.authorization.k8s.io/v1\nkind: ClusterRoleBinding\nmetadata: {name: platform-node-viewers}\nsubjects:\n- kind: Group\n  name: platform:viewers\n  apiGroup: rbac.authorization.k8s.io\nroleRef:\n  kind: ClusterRole\n  name: node-inventory\n  apiGroup: rbac.authorization.k8s.io\nEOF\nkubectl auth can-i list nodes --as=platform-user --as-group=platform:viewers"}],
 "points": 1,
},
{
 "id": 3, "title": "Save an etcd snapshot", "category": ARCH, "instance": "labs-control",
 "domain": ARCH, "topics": ["etcd", "backup"],
 "docs": [{"title": "Operating etcd for Kubernetes", "url": "https://kubernetes.io/docs/tasks/administer-cluster/configure-upgrade-etcd/"}, {"title": "Backing up an etcd cluster", "url": "https://kubernetes.io/docs/tasks/administer-cluster/configure-upgrade-etcd/#backing-up-an-etcd-cluster"}],
 "prompt": """<p>Take a consistent etcd snapshot and save it as <code>/course/cka/03/etcd-backup.db</code>. The control-plane etcd listens on <code>https://127.0.0.1:2379</code>; use the kubeadm-managed CA and server certificate/key from <code>/etc/kubernetes/pki/etcd</code>.</p>
<p>The file must be a valid etcd snapshot that can be inspected with <code>etcdctl snapshot status</code>.</p>""",
 "hints": ["Set <code>ETCDCTL_API=3</code>.", "Use <code>--cacert</code>, <code>--cert</code> and <code>--key</code> with <code>snapshot save</code>."],
 "solution": [{"title": "Create the snapshot", "text": "", "code": "sudo mkdir -p /course/cka/03 && sudo chmod 777 /course/cka/03\nsudo ETCDCTL_API=3 etcdctl --endpoints=https://127.0.0.1:2379 --cacert=/etc/kubernetes/pki/etcd/ca.crt --cert=/etc/kubernetes/pki/etcd/server.crt --key=/etc/kubernetes/pki/etcd/server.key snapshot save /course/cka/03/etcd-backup.db\nsudo chmod 644 /course/cka/03/etcd-backup.db\nETCDCTL_API=3 etcdctl snapshot status /course/cka/03/etcd-backup.db"}],
 "points": 1,
},
{
 "id": 4, "title": "Install the audit-board Helm chart", "category": ARCH, "instance": "labs-control",
 "domain": ARCH, "topics": ["Helm"],
 "docs": [{"title": "Helm docs — Using Helm", "url": "https://helm.sh/docs/intro/using_helm/"}, {"title": "Helm charts", "url": "https://helm.sh/docs/topics/charts/"}],
 "prompt": """<p>Install the local chart at <code>/course/cka/04/audit-board</code> as release <code>audit-board</code> in namespace <code>cka-helm</code>. Use three replicas and image tag <code>1.27</code>.</p>
<p>Its Deployment is named <code>audit-board</code> and must be Ready. The release must remain installed in <code>cka-helm</code>.</p>""",
 "hints": ["Read the supplied <code>values.yaml</code> to see the keys.", "Use <code>helm upgrade --install</code> so the command is safe to repeat."],
 "solution": [{"title": "Install the chart", "text": "", "code": "helm upgrade --install audit-board /course/cka/04/audit-board -n cka-helm --create-namespace --set replicaCount=3 --set image.tag=1.27 --wait --timeout 2m"}],
 "points": 1,
},
{
 "id": 5, "title": "Apply the site-config overlay", "category": ARCH, "instance": "labs-control",
 "domain": ARCH, "topics": ["Kustomize"],
 "docs": [{"title": "Kustomize", "url": "https://kubernetes.io/docs/tasks/manage-kubernetes-objects/kustomization/"}],
 "prompt": """<p>Apply the Kustomize overlay at <code>/course/cka/05/site-config</code>. It must produce Deployment <code>site-config</code> in namespace <code>cka-kustomize</code> with two replicas and container image <code>nginx:1.27</code>.</p>
<p>The overlay also adds the label <code>managed-by=kustomize</code> to the Deployment. Do not edit the base namespace to fit the overlay.</p>""",
 "hints": ["The kustomization is already in place; check what it renders with <code>kubectl kustomize</code>.", "If the namespace does not exist, create it or let your <code>kubectl apply -k</code> output guide you."],
 "solution": [{"title": "Render and apply", "text": "", "code": "kubectl create namespace cka-kustomize --dry-run=client -o yaml | kubectl apply -f -\nkubectl apply -k /course/cka/05/site-config\nkubectl rollout status deployment/site-config -n cka-kustomize"}],
 "points": 1,
},
{
 "id": 6, "title": "Install a governance custom resource", "category": ARCH, "instance": "labs-control",
 "domain": ARCH, "topics": ["CRD", "custom resources"],
 "docs": [{"title": "Custom Resources", "url": "https://kubernetes.io/docs/concepts/extend-kubernetes/api-extension/custom-resources/"}],
 "prompt": """<p>Install the CRD defined in <code>/course/cka/06/compliance-crd.yaml</code>, then create a custom resource <code>monthly-review</code> in namespace <code>cka-governance</code>.</p>
<p>Use <code>apiVersion: governance.labs/v1</code>, kind <code>ComplianceCheck</code>, with <code>spec.interval: monthly</code> and <code>spec.owner: platform-team</code>. Wait until the CRD is Established first.</p>""",
 "hints": ["The CRD is namespaced; the object must include the namespace.", "Apply the CRD, wait for it, then apply the object."],
 "solution": [{"title": "Install the CRD and object", "text": "", "code": "kubectl apply -f /course/cka/06/compliance-crd.yaml\nkubectl wait --for=condition=Established crd/compliancechecks.governance.labs --timeout=60s\ncat <<'EOF' | kubectl apply -f -\napiVersion: governance.labs/v1\nkind: ComplianceCheck\nmetadata:\n  name: monthly-review\n  namespace: cka-governance\nspec:\n  interval: monthly\n  owner: platform-team\nEOF"}],
 "points": 1,
},
{
 "id": 7, "title": "Plan a highly available kubeadm control plane", "category": ARCH, "instance": "labs-control",
 "domain": ARCH, "topics": ["kubeadm", "HA control plane"],
 "docs": [{"title": "Creating highly available clusters with kubeadm", "url": "https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/high-availability/"}, {"title": "kubeadm configuration API", "url": "https://kubernetes.io/docs/reference/config-api/kubeadm-config.v1beta4/"}],
 "prompt": """<p>Complete the file <code>/course/cka/07/kubeadm-ha.yaml</code> for a kubeadm ClusterConfiguration. Use Kubernetes <code>v1.37.4</code>, advertise the API endpoint <code>api.labs.local:6443</code>, and use Pod subnet <code>10.244.0.0/16</code> and Service subnet <code>10.96.0.0/12</code>.</p>
<p>The result must be a valid kubeadm configuration with a <code>ClusterConfiguration</code> document; setting <code>controlPlaneEndpoint</code> is what lets multiple control-plane nodes share one endpoint.</p>""",
 "hints": ["Use <code>apiVersion: kubeadm.k8s.io/v1beta4</code> and <code>kind: ClusterConfiguration</code>.", "<code>networking.podSubnet</code> and <code>networking.serviceSubnet</code> live under the ClusterConfiguration."],
 "solution": [{"title": "Write the configuration", "text": "", "code": "cat > /course/cka/07/kubeadm-ha.yaml <<'EOF'\napiVersion: kubeadm.k8s.io/v1beta4\nkind: ClusterConfiguration\nkubernetesVersion: v1.37.4\ncontrolPlaneEndpoint: api.labs.local:6443\nnetworking:\n  podSubnet: 10.244.0.0/16\n  serviceSubnet: 10.96.0.0/12\nEOF\nkubectl version --client -o yaml | head"}],
 "points": 1,
},
{
 "id": 8, "title": "Report control-plane certificate expiry", "category": ARCH, "instance": "labs-control",
 "domain": ARCH, "topics": ["cluster lifecycle", "certificates"],
 "docs": [{"title": "Certificate Management with kubeadm", "url": "https://kubernetes.io/docs/tasks/administer-cluster/kubeadm/kubeadm-certs/"}],
 "prompt": """<p>Run kubeadm's certificate-expiry check on this control plane and save its full text output to <code>/course/cka/08/certificates.txt</code>.</p>
<p>The file must include the certificate names and their expiry information. Use the existing cluster certificates; do not renew them.</p>""",
 "hints": ["<code>sudo kubeadm certs check-expiration</code>.", "Redirect stdout to the requested file and inspect it."],
 "solution": [{"title": "Capture the report", "text": "", "code": "sudo mkdir -p /course/cka/08 && sudo chmod 777 /course/cka/08\nsudo kubeadm certs check-expiration > /course/cka/08/certificates.txt\nhead -12 /course/cka/08/certificates.txt"}],
 "points": 1,
},
{
 "id": 9, "title": "Mount a persistent library volume", "category": STO, "instance": "labs-control",
 "domain": STO, "topics": ["PersistentVolume", "PersistentVolumeClaim"],
 "docs": [{"title": "Persistent Volumes", "url": "https://kubernetes.io/docs/concepts/storage/persistent-volumes/"}],
 "prompt": """<p>The cluster has a 1Gi PersistentVolume named <code>library-store</code>. In namespace <code>cka-storage</code>, create PVC <code>library-claim</code> for <code>500Mi</code>, ReadWriteOnce, with <code>storageClassName: \"\"</code>.</p>
<p>Then create Pod <code>catalog-reader</code> using <code>busybox:1.36</code> (run <code>sleep 3600</code>) and mount the claim at <code>/library</code>. The claim must be Bound and the Pod Running.</p>""",
 "hints": ["Match the PV's class exactly; an empty string means no class.", "The Pod must reference the claim in <code>volumes[].persistentVolumeClaim.claimName</code>."],
 "solution": [{"title": "Create the claim and reader Pod", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: v1\nkind: PersistentVolumeClaim\nmetadata: {name: library-claim, namespace: cka-storage}\nspec:\n  accessModes: [ReadWriteOnce]\n  storageClassName: \"\"\n  resources: {requests: {storage: 500Mi}}\n---\napiVersion: v1\nkind: Pod\nmetadata: {name: catalog-reader, namespace: cka-storage}\nspec:\n  containers:\n  - name: reader\n    image: busybox:1.36\n    command: [\"sh\", \"-c\", \"sleep 3600\"]\n    volumeMounts: [{name: library, mountPath: /library}]\n  volumes:\n  - name: library\n    persistentVolumeClaim: {claimName: library-claim}\nEOF\nkubectl wait --for=jsonpath='{.status.phase}'=Bound pvc/library-claim -n cka-storage --timeout=60s\nkubectl wait --for=condition=Ready pod/catalog-reader -n cka-storage --timeout=120s"}],
 "points": 1,
},
{
 "id": 10, "title": "Configure delayed binding with a StorageClass", "category": STO, "instance": "labs-control",
 "domain": STO, "topics": ["StorageClass", "volume binding"],
 "docs": [{"title": "Storage Classes", "url": "https://kubernetes.io/docs/concepts/storage/storage-classes/"}],
 "prompt": """<p>A PersistentVolume <code>report-store</code> is already labelled with StorageClass <code>deferred-reports</code>. Create StorageClass <code>deferred-reports</code> using provisioner <code>kubernetes.io/no-provisioner</code>, <code>volumeBindingMode: WaitForFirstConsumer</code> and <code>reclaimPolicy: Retain</code>.</p>
<p>Then create PVC <code>report-claim</code> in namespace <code>cka-storage</code>, 500Mi ReadWriteOnce, using that class. Also create Pod <code>report-reader</code> with <code>busybox:1.36</code> (<code>sleep 3600</code>) that mounts the claim at <code>/reports</code>. The claim must bind and the Pod run.</p>""",
 "hints": ["The StorageClass is cluster-scoped; the PVC and Pod are namespaced.", "WaitForFirstConsumer binding happens after the Pod has been scheduled."],
 "solution": [{"title": "Create the StorageClass, PVC and Pod", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: storage.k8s.io/v1\nkind: StorageClass\nmetadata: {name: deferred-reports}\nprovisioner: kubernetes.io/no-provisioner\nvolumeBindingMode: WaitForFirstConsumer\nreclaimPolicy: Retain\n---\napiVersion: v1\nkind: PersistentVolumeClaim\nmetadata: {name: report-claim, namespace: cka-storage}\nspec:\n  accessModes: [ReadWriteOnce]\n  storageClassName: deferred-reports\n  resources: {requests: {storage: 500Mi}}\n---\napiVersion: v1\nkind: Pod\nmetadata: {name: report-reader, namespace: cka-storage}\nspec:\n  containers:\n  - name: reader\n    image: busybox:1.36\n    command: [\"sh\", \"-c\", \"sleep 3600\"]\n    volumeMounts: [{name: reports, mountPath: /reports}]\n  volumes:\n  - name: reports\n    persistentVolumeClaim: {claimName: report-claim}\nEOF\nkubectl wait --for=jsonpath='{.status.phase}'=Bound pvc/report-claim -n cka-storage --timeout=120s\nkubectl wait --for=condition=Ready pod/report-reader -n cka-storage --timeout=120s"}],
 "points": 1,
},
{
 "id": 11, "title": "Roll payments back to a known good release", "category": WORK, "instance": "labs-control",
 "domain": WORK, "topics": ["Deployment", "rollback"],
 "docs": [{"title": "Deployments", "url": "https://kubernetes.io/docs/concepts/workloads/controllers/deployment/"}, {"title": "kubectl rollout undo", "url": "https://kubernetes.io/docs/reference/kubectl/generated/kubectl_rollout/kubectl_rollout_undo/"}],
 "prompt": """<p>Deployment <code>payments-api</code> in namespace <code>cka-workloads</code> has been updated twice since its first known-good release. Roll it back to <b>revision 1</b> and wait for the Deployment to become Ready again.</p>""",
 "hints": ["<code>kubectl rollout history deployment/payments-api -n cka-workloads</code>.", "Use <code>kubectl rollout undo ... --to-revision=1</code>."],
 "solution": [{"title": "Roll back", "text": "", "code": "kubectl rollout history deployment/payments-api -n cka-workloads\nkubectl rollout undo deployment/payments-api -n cka-workloads --to-revision=1\nkubectl rollout status deployment/payments-api -n cka-workloads --timeout=120s"}],
 "points": 1,
},
{
 "id": 12, "title": "Autoscale the render workers", "category": WORK, "instance": "labs-control",
 "domain": WORK, "topics": ["HorizontalPodAutoscaler"],
 "docs": [{"title": "Horizontal Pod Autoscaling", "url": "https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/"}],
 "prompt": """<p>Deployment <code>render-worker</code> in namespace <code>cka-workloads</code> has a CPU request on its container. Create a HorizontalPodAutoscaler <code>render-hpa</code> for it using <code>autoscaling/v2</code>:</p>
<ul><li>minimum 2, maximum 5 replicas,</li><li>target 60% average CPU utilisation.</li></ul>
<p>The HPA must target the Deployment's scale subresource and be accepted by the controller.</p>""",
 "hints": ["Use <code>scaleTargetRef</code> with <code>apiVersion: apps/v1</code>, <code>kind: Deployment</code> and its name.", "Target averageUtilization 60 for Resource CPU."],
 "solution": [{"title": "Create the HPA", "text": "", "code": "kubectl autoscale deployment render-worker -n cka-workloads --name=render-hpa --min=2 --max=5 --cpu-percent=60 --dry-run=client -o yaml | kubectl apply -f -"}],
 "points": 1,
},
{
 "id": 13, "title": "Pin a cache Pod to a fast node", "category": WORK, "instance": "labs-control",
 "domain": WORK, "topics": ["node affinity", "labels", "scheduling"],
 "docs": [{"title": "Assigning Pods to Nodes", "url": "https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/"}],
 "prompt": """<p>Label node <code>labs-worker-1</code> with <code>tier=fast</code>. Then create Pod <code>fast-cache</code> in namespace <code>cka-scheduling</code>, image <code>busybox:1.36</code>, running <code>sleep 3600</code>.</p>
<p>Give it a required node affinity for <code>tier=fast</code> using a node selector term with matchExpressions. It must be Running on <code>labs-worker-1</code>.</p>""",
 "hints": ["Use <code>kubectl label node labs-worker-1 tier=fast</code>.", "Use <code>requiredDuringSchedulingIgnoredDuringExecution</code> with an <code>In</code> expression."],
 "solution": [{"title": "Label the node and create the Pod", "text": "", "code": "kubectl label node labs-worker-1 tier=fast --overwrite\ncat <<'EOF' | kubectl apply -f -\napiVersion: v1\nkind: Pod\nmetadata: {name: fast-cache, namespace: cka-scheduling}\nspec:\n  containers:\n  - name: cache\n    image: busybox:1.36\n    command: [\"sh\", \"-c\", \"sleep 3600\"]\n  affinity:\n    nodeAffinity:\n      requiredDuringSchedulingIgnoredDuringExecution:\n        nodeSelectorTerms:\n        - matchExpressions:\n          - key: tier\n            operator: In\n            values: [fast]\nEOF\nkubectl wait --for=condition=Ready pod/fast-cache -n cka-scheduling --timeout=90s"}],
 "points": 1,
},
{
 "id": 14, "title": "Repair checkout-worker from its logs", "category": TROUBLE, "instance": "labs-control",
 "domain": TROUBLE, "topics": ["debugging", "Deployment", "ConfigMap"],
 "docs": [{"title": "Debug running Pods", "url": "https://kubernetes.io/docs/tasks/debug/debug-application/debug-running-pods/"}, {"title": "ConfigMaps", "url": "https://kubernetes.io/docs/concepts/configuration/configmap/"}],
 "prompt": """<p>Deployment <code>checkout-worker</code> in namespace <code>cka-troubleshoot</code> is crash-looping. Inspect its Pods and logs, then repair it so it has 2 available replicas.</p>
<p>The worker expects JSON configuration at <code>/etc/checkout/config.json</code> containing <code>retryLimit: 4</code>. A suitable file is at <code>/course/cka/14/config.json</code>. Keep the Deployment name and its <code>busybox:1.36</code> image; you may add a ConfigMap and volume mount.</p>""",
 "hints": ["<code>kubectl describe deployment checkout-worker -n cka-troubleshoot</code> and <code>kubectl logs</code> show what is missing.", "Create a ConfigMap containing config.json and mount the key as a file, not as a directory if you want the exact path."],
 "solution": [{"title": "Provide the missing configuration", "text": "", "code": "kubectl create configmap checkout-config -n cka-troubleshoot --from-file=config.json=/course/cka/14/config.json\nkubectl patch deployment checkout-worker -n cka-troubleshoot --type=json -p='[{\"op\":\"add\",\"path\":\"/spec/template/spec/volumes\",\"value\":[{\"name\":\"checkout-config\",\"configMap\":{\"name\":\"checkout-config\"}}]},{\"op\":\"add\",\"path\":\"/spec/template/spec/containers/0/volumeMounts\",\"value\":[{\"name\":\"checkout-config\",\"mountPath\":\"/etc/checkout\",\"readOnly\":true}]}]'\nkubectl rollout status deployment/checkout-worker -n cka-troubleshoot --timeout=120s"}],
 "points": 1,
},
{
 "id": 15, "title": "Repair payment service discovery", "category": TROUBLE, "instance": "labs-control",
 "domain": TROUBLE, "topics": ["Services", "endpoints", "CoreDNS", "debugging"],
 "docs": [{"title": "Debugging Services", "url": "https://kubernetes.io/docs/tasks/debug/debug-application/debug-service/"}, {"title": "DNS for Services and Pods", "url": "https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/"}],
 "prompt": """<p>Pod <code>netcheck</code> in namespace <code>cka-troubleshoot</code> cannot reach <code>http://payments-api.cka-troubleshoot.svc.cluster.local</code>. Visit the Service <code>payments-api</code>, its EndpointSlices and the Deployment <code>payments-api</code> to find the mistakes.</p>
<p>Repair the Service so the URL resolves and returns the nginx welcome page from the existing <code>payments-api</code> Pods. Do not change the Deployment; the Service must keep port 80. DNS resolution of the Service name is part of the check.</p>""",
 "hints": ["Compare the Service selector with the Pod labels and its targetPort with the container port.", "You can test with <code>kubectl exec netcheck -n cka-troubleshoot -- wget -qO- http://payments-api.cka-troubleshoot.svc.cluster.local</code>."],
 "solution": [{"title": "Fix the selector and target port", "text": "", "code": "kubectl patch service payments-api -n cka-troubleshoot --type=merge -p '{\"spec\":{\"selector\":{\"app\":\"payments-api\",\"tier\":\"api\"},\"ports\":[{\"name\":\"http\",\"port\":80,\"protocol\":\"TCP\",\"targetPort\":80}]}}'\nkubectl get endpointslice -n cka-troubleshoot -l kubernetes.io/service-name=payments-api\nkubectl exec netcheck -n cka-troubleshoot -- wget -q -T3 -O- http://payments-api.cka-troubleshoot.svc.cluster.local"}],
 "points": 1,
},
{
 "id": 16, "title": "Restrict the database to API traffic", "category": NET, "instance": "labs-control",
 "domain": NET, "topics": ["NetworkPolicy"],
 "docs": [{"title": "Network Policies", "url": "https://kubernetes.io/docs/concepts/services-networking/network-policies/"}],
 "prompt": """<p>Namespace <code>cka-net</code> has Pods <code>api</code> (label <code>app=api</code>), <code>database</code> (<code>app=database</code>) and <code>outsider</code> (<code>app=outsider</code>). Service <code>database</code> exposes the database on TCP port 80.</p>
<p>Create NetworkPolicy <code>database-allow-api</code> that selects the database Pods, allows Ingress only from Pods labelled <code>app=api</code> on TCP port 80, and blocks traffic from <code>outsider</code>.</p>""",
 "hints": ["The podSelector chooses the Pods protected by the policy.", "A single ingress rule with a from podSelector and a ports entry is enough."],
 "solution": [{"title": "Apply the NetworkPolicy", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: networking.k8s.io/v1\nkind: NetworkPolicy\nmetadata: {name: database-allow-api, namespace: cka-net}\nspec:\n  podSelector:\n    matchLabels: {app: database}\n  policyTypes: [Ingress]\n  ingress:\n  - from:\n    - podSelector: {matchLabels: {app: api}}\n    ports:\n    - protocol: TCP\n      port: 80\nEOF"}],
 "points": 1,
},
{
 "id": 17, "title": "Route traffic through the Gateway API", "category": NET, "instance": "labs-control",
 "domain": NET, "topics": ["Gateway API", "HTTPRoute", "Ingress traffic"],
 "docs": [{"title": "Gateway API", "url": "https://gateway-api.sigs.k8s.io/"}, {"title": "Gateway API — HTTPRoute", "url": "https://gateway-api.sigs.k8s.io/reference/spec/#gateway.networking.k8s.io/v1.HTTPRoute"}],
 "prompt": """<p>Namespace <code>cka-gateway</code> contains Deployment and Service <code>hello</code> (port 80). The cluster has GatewayClass <code>nginx</code>.</p>
<p>Create Gateway <code>edge</code> in that namespace with <code>gatewayClassName: nginx</code> and one HTTP listener on port 80, allowed to attach routes from the same namespace. Create HTTPRoute <code>hello-route</code> with hostname <code>hello.labs.local</code>, a Prefix path <code>/</code>, parentRef to <code>edge</code>, and backend Service <code>hello</code> port 80. The Gateway and route must be accepted.</p>""",
 "hints": ["Use <code>allowedRoutes.namespaces.from: Same</code> on the listener.", "Check status conditions on the Gateway and HTTPRoute after applying them."],
 "solution": [{"title": "Create the Gateway and HTTPRoute", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: gateway.networking.k8s.io/v1\nkind: Gateway\nmetadata: {name: edge, namespace: cka-gateway}\nspec:\n  gatewayClassName: nginx\n  listeners:\n  - name: http\n    protocol: HTTP\n    port: 80\n    allowedRoutes:\n      namespaces:\n        from: Same\n---\napiVersion: gateway.networking.k8s.io/v1\nkind: HTTPRoute\nmetadata: {name: hello-route, namespace: cka-gateway}\nspec:\n  parentRefs:\n  - name: edge\n  hostnames: [hello.labs.local]\n  rules:\n  - matches:\n    - path: {type: PathPrefix, value: /}\n    backendRefs:\n    - name: hello\n      port: 80\nEOF\nkubectl get gateway,httproute -n cka-gateway"}],
 "points": 1,
},
]
