"""Original CKAD practice catalogue for K8s Learning Labs."""

META = {
    "name": "K8s Learning Labs — CKAD",
    "source": "Original exercises for K8s Learning Labs, aligned to the public Linux Foundation CKAD competencies (Kubernetes v1.37).",
    "clusterVersion": "v1.37.4",
    "total": 17,
    "timeLimitMinutes": 120,
}
D = "Application Design and Build"
DEP = "Application Deployment"
OBS = "Application Observability and Maintenance"
ENV = "Application Environment, Configuration and Security"
NET = "Services and Networking"

SCENARIOS = [
{
 "id": 1, "title": "Ship the greeting image", "category": D, "instance": "labs-control",
 "domain": "Application Design and Build", "topics": ["container images", "Deployment"],
 "docs": [
  {"title": "Images", "url": "https://kubernetes.io/docs/concepts/containers/images/"},
  {"title": "Deployments", "url": "https://kubernetes.io/docs/concepts/workloads/controllers/deployment/"},
 ],
 "prompt": """<p>The small landing page in <code>/course/ckad/01</code> is built from a BusyBox image. The current Dockerfile exposes the wrong port and runs as root.</p>
<ul><li>Update the Dockerfile so BusyBox httpd serves <code>index.html</code> from <code>/var/www/index.html</code> on port <code>8080</code>, and the image runs as UID <code>10001</code>.</li>
<li>Build and push the image as <code>registry.labs.local:5000/ckad/greeter:v1</code>.</li>
<li>Create Deployment <code>greeter</code> in namespace <code>ckad-build</code> with container <code>web</code>, two replicas and that image. It must become Ready.</li></ul>
<p>The local registry is reachable as <code>registry.labs.local:5000</code>; use <code>sudo docker</code> if your shell asks for permission.</p>""",
 "hints": ["Remember <code>USER</code>, <code>EXPOSE</code> and the directory httpd serves from.", "After pushing, the Deployment pulls from the local registry; <code>kubectl describe pod</code> shows pull events."],
 "solution": [
  {"title": "Fix the Dockerfile", "text": "Serve /var/www as UID 10001 on port 8080.", "code": "cat > /course/ckad/01/Dockerfile <<'EOF'\nFROM busybox:1.36\nCOPY index.html /var/www/index.html\nWORKDIR /var/www\nUSER 10001\nEXPOSE 8080\nCMD [\"busybox\", \"httpd\", \"-f\", \"-p\", \"8080\"]\nEOF\ncd /course/ckad/01 && sudo docker build -t registry.labs.local:5000/ckad/greeter:v1 . && sudo docker push registry.labs.local:5000/ckad/greeter:v1"},
  {"title": "Create the Deployment", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: greeter\n  namespace: ckad-build\nspec:\n  replicas: 2\n  selector:\n    matchLabels: {app: greeter}\n  template:\n    metadata:\n      labels: {app: greeter}\n    spec:\n      containers:\n      - name: web\n        image: registry.labs.local:5000/ckad/greeter:v1\n        ports:\n        - containerPort: 8080\nEOF\nkubectl rollout status deployment/greeter -n ckad-build"},
 ], "points": 1,
},
{
 "id": 2, "title": "Fix the inventory CronJob", "category": D, "instance": "labs-control",
 "domain": "Application Design and Build", "topics": ["CronJob", "workload choice"],
 "docs": [{"title": "CronJobs", "url": "https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/"}],
 "prompt": """<p>An incomplete CronJob called <code>inventory-sync</code> already exists in namespace <code>ckad-jobs</code>. The team needs it to run every 15 minutes without overlapping runs.</p>
<p>Patch it so that it:</p>
<ul><li>uses schedule <code>*/15 * * * *</code>,</li>
<li>forbids concurrent runs,</li>
<li>keeps at most <code>2</code> successful Jobs and <code>1</code> failed Job, and</li>
<li>keeps container <code>counter</code>, image <code>busybox:1.36</code>, and its <code>echo inventory-check</code> command.</li></ul>""",
 "hints": ["Use <code>kubectl edit cronjob inventory-sync -n ckad-jobs</code> or a JSON patch.", "The fields are under the CronJob's <code>spec</code>; the container command is inside <code>spec.jobTemplate.spec.template.spec.containers</code>."],
 "solution": [{"title": "Patch the CronJob", "text": "", "code": "kubectl patch cronjob inventory-sync -n ckad-jobs --type=merge -p '{\"spec\":{\"schedule\":\"*/15 * * * *\",\"concurrencyPolicy\":\"Forbid\",\"successfulJobsHistoryLimit\":2,\"failedJobsHistoryLimit\":1}}'"}],
 "points": 1,
},
{
 "id": 3, "title": "Add a checkout log sidecar", "category": D, "instance": "labs-control",
 "domain": "Application Design and Build", "topics": ["sidecar", "multi-container Pods", "emptyDir"],
 "docs": [{"title": "Sidecar containers", "url": "https://kubernetes.io/docs/concepts/workloads/pods/sidecar-containers/"}, {"title": "Volumes", "url": "https://kubernetes.io/docs/concepts/storage/volumes/"}],
 "prompt": """<p>Deployment <code>checkout</code> in namespace <code>ckad-patterns</code> has one container, <code>api</code>, which appends dates to <code>/var/log/checkout/access.log</code>.</p>
<p>Add a sidecar named <code>log-tail</code> to its Pod template. It must use <code>busybox:1.36</code> and follow that same file with <code>tail -F</code>. Both containers must mount a shared emptyDir volume named <code>checkout-logs</code> at <code>/var/log/checkout</code>. The Deployment must roll out successfully.</p>""",
 "hints": ["Add the volume once under the Pod spec and add a volumeMount to both containers.", "An emptyDir exists for the lifetime of the Pod, so it fits this shared-log case."],
 "solution": [{"title": "Patch the Deployment", "text": "", "code": "kubectl patch deployment checkout -n ckad-patterns --type=json -p='[{\"op\":\"add\",\"path\":\"/spec/template/spec/volumes\",\"value\":[{\"name\":\"checkout-logs\",\"emptyDir\":{}}]},{\"op\":\"add\",\"path\":\"/spec/template/spec/containers/0/volumeMounts\",\"value\":[{\"name\":\"checkout-logs\",\"mountPath\":\"/var/log/checkout\"}]},{\"op\":\"add\",\"path\":\"/spec/template/spec/containers/-\",\"value\":{\"name\":\"log-tail\",\"image\":\"busybox:1.36\",\"command\":[\"/bin/sh\",\"-c\",\"tail -F /var/log/checkout/access.log\"],\"volumeMounts\":[{\"name\":\"checkout-logs\",\"mountPath\":\"/var/log/checkout\"}]}}]'\nkubectl rollout status deployment/checkout -n ckad-patterns"}],
 "points": 1,
},
{
 "id": 4, "title": "Generate a report with an initContainer", "category": D, "instance": "labs-control",
 "domain": "Application Design and Build", "topics": ["init containers", "emptyDir"],
 "docs": [{"title": "Init containers", "url": "https://kubernetes.io/docs/concepts/workloads/pods/init-containers/"}],
 "prompt": """<p>Create Pod <code>report-builder</code> in namespace <code>ckad-patterns</code>.</p>
<ul><li>Init container <code>seed</code> uses <code>busybox:1.36</code> and writes exactly <code>ready-to-build</code> (no trailing label) to <code>/work/report.txt</code>.</li>
<li>Main container <code>report</code> uses <code>busybox:1.36</code>, prints the file and then sleeps for 3600 seconds.</li>
<li>Both containers share emptyDir volume <code>work</code>, mounted at <code>/work</code>.</li></ul>""",
 "hints": ["Use <code>echo -n ready-to-build &gt; /work/report.txt</code> in the init container.", "The main container must mount the same volume before it can read the result."],
 "solution": [{"title": "Create the Pod", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: v1\nkind: Pod\nmetadata:\n  name: report-builder\n  namespace: ckad-patterns\nspec:\n  volumes:\n  - name: work\n    emptyDir: {}\n  initContainers:\n  - name: seed\n    image: busybox:1.36\n    command: [\"/bin/sh\", \"-c\", \"echo -n ready-to-build > /work/report.txt\"]\n    volumeMounts:\n    - {name: work, mountPath: /work}\n  containers:\n  - name: report\n    image: busybox:1.36\n    command: [\"/bin/sh\", \"-c\", \"cat /work/report.txt; sleep 3600\"]\n    volumeMounts:\n    - {name: work, mountPath: /work}\nEOF\nkubectl wait --for=condition=Ready pod/report-builder -n ckad-patterns --timeout=90s"}],
 "points": 1,
},
{
 "id": 5, "title": "Bind a claim to a static volume", "category": D, "instance": "labs-control",
 "domain": "Application Design and Build", "topics": ["PersistentVolume", "PersistentVolumeClaim", "volumes"],
 "docs": [{"title": "Persistent Volumes", "url": "https://kubernetes.io/docs/concepts/storage/persistent-volumes/"}, {"title": "Configure a Pod to use a PVC", "url": "https://kubernetes.io/docs/tasks/configure-pod-container/configure-persistent-volume-storage/"}],
 "prompt": """<p>PersistentVolume <code>media-store</code> already exists in the cluster. Create in namespace <code>ckad-storage</code>:</p>
<ul><li>PVC <code>media-claim</code> requesting <code>500Mi</code> with access mode <code>ReadWriteOnce</code> and no StorageClass (<code>storageClassName: \"\"</code>).</li>
<li>Pod <code>album-reader</code> using <code>busybox:1.36</code>, running <code>sleep 3600</code>, with the claim mounted at <code>/mnt/media</code>.</li></ul>
<p>The PVC must become Bound and the Pod must run.</p>""",
 "hints": ["<code>storageClassName: \"\"</code> is different from omitting the field.", "A pre-created PV with no claimRef is bound by matching capacity, access modes and class."],
 "solution": [{"title": "Create the PVC and Pod", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: v1\nkind: PersistentVolumeClaim\nmetadata:\n  name: media-claim\n  namespace: ckad-storage\nspec:\n  accessModes: [ReadWriteOnce]\n  storageClassName: \"\"\n  resources:\n    requests:\n      storage: 500Mi\n---\napiVersion: v1\nkind: Pod\nmetadata:\n  name: album-reader\n  namespace: ckad-storage\nspec:\n  containers:\n  - name: reader\n    image: busybox:1.36\n    command: [\"sh\", \"-c\", \"sleep 3600\"]\n    volumeMounts:\n    - name: media\n      mountPath: /mnt/media\n  volumes:\n  - name: media\n    persistentVolumeClaim:\n      claimName: media-claim\nEOF\nkubectl wait --for=jsonpath='{.status.phase}'=Bound pvc/media-claim -n ckad-storage --timeout=60s\nkubectl wait --for=condition=Ready pod/album-reader -n ckad-storage --timeout=120s"}],
 "points": 1,
},
{
 "id": 6, "title": "Roll the catalog forward safely", "category": DEP, "instance": "labs-control",
 "domain": "Application Deployment", "topics": ["Deployment", "rolling updates"],
 "docs": [{"title": "Deployments", "url": "https://kubernetes.io/docs/concepts/workloads/controllers/deployment/"}, {"title": "kubectl rollout", "url": "https://kubernetes.io/docs/reference/kubectl/generated/kubectl_rollout/"}],
 "prompt": """<p>Deployment <code>catalog</code> in namespace <code>ckad-deploy</code> runs three replicas of <code>nginx:1.25</code>.</p>
<p>Update it to <code>nginx:1.27</code> with a rolling update that allows one extra Pod and zero unavailable Pods. Keep three replicas and wait for the rollout to succeed.</p>""",
 "hints": ["Set <code>spec.strategy.rollingUpdate.maxSurge: 1</code> and <code>maxUnavailable: 0</code>.", "Check with <code>kubectl rollout status deployment/catalog -n ckad-deploy</code>."],
 "solution": [{"title": "Set the image and strategy", "text": "", "code": "kubectl patch deployment catalog -n ckad-deploy --type=merge -p '{\"spec\":{\"strategy\":{\"type\":\"RollingUpdate\",\"rollingUpdate\":{\"maxSurge\":1,\"maxUnavailable\":0}}}}'\nkubectl set image deployment/catalog web=nginx:1.27 -n ckad-deploy\nkubectl rollout status deployment/catalog -n ckad-deploy --timeout=120s"}],
 "points": 1,
},
{
 "id": 7, "title": "Cut over to the green release", "category": DEP, "instance": "labs-control",
 "domain": "Application Deployment", "topics": ["blue/green", "Services", "labels"],
 "docs": [{"title": "Using labels", "url": "https://kubernetes.io/docs/concepts/overview/working-with-objects/labels/"}, {"title": "Service", "url": "https://kubernetes.io/docs/concepts/services-networking/service/"}],
 "prompt": """<p>Namespace <code>ckad-deploy</code> has a blue release: Deployment <code>checkout-blue</code> (2 replicas) and Service <code>checkout-svc</code>. The service currently selects <code>track=blue</code>.</p>
<p>Create Deployment <code>checkout-green</code> with 2 replicas using <code>nginx:1.27</code> and Pod labels <code>app=checkout</code>, <code>track=green</code>. Then change <code>checkout-svc</code> to select only the green Pods. Leave the blue Deployment running.</p>""",
 "hints": ["The green Pod template labels must be selected by the Service.", "The Service should keep port 80 and target port 80."],
 "solution": [{"title": "Create green and cut over the Service", "text": "", "code": 'cat <<\'EOF\' | kubectl apply -f -\napiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: checkout-green\n  namespace: ckad-deploy\nspec:\n  replicas: 2\n  selector:\n    matchLabels:\n      app: checkout\n      track: green\n  template:\n    metadata:\n      labels:\n        app: checkout\n        track: green\n    spec:\n      containers:\n      - name: web\n        image: nginx:1.27\nEOF\nkubectl patch service checkout-svc -n ckad-deploy --type=merge -p \'{"spec":{"selector":{"app":"checkout","track":"green"}}}\'\nkubectl rollout status deployment/checkout-green -n ckad-deploy --timeout=120s'}],
 "points": 1,
},
{
 "id": 8, "title": "Install the ledger Helm chart", "category": DEP, "instance": "labs-control",
 "domain": "Application Deployment", "topics": ["Helm"],
 "docs": [{"title": "Helm docs — Using Helm", "url": "https://helm.sh/docs/intro/using_helm/"}, {"title": "Helm charts", "url": "https://helm.sh/docs/topics/charts/"}],
 "prompt": """<p>Install the supplied chart at <code>/course/ckad/08/ledger</code> as Helm release <code>ledger</code> in namespace <code>ckad-helm</code>.</p>
<ul><li>Use two replicas and image tag <code>1.27-alpine</code>.</li>
<li>The chart's Deployment is named <code>ledger</code>; it must become Ready.</li>
<li>Keep the release installed in the <code>ckad-helm</code> namespace. No extra repositories are needed.</li></ul>""",
 "hints": ["Override <code>replicaCount</code> and <code>image.tag</code> with <code>--set</code>.", "Use <code>helm list -n ckad-helm</code> to confirm the release."],
 "solution": [{"title": "Install from the local chart", "text": "", "code": "helm upgrade --install ledger /course/ckad/08/ledger -n ckad-helm --create-namespace --set replicaCount=2 --set image.tag=1.27-alpine --wait --timeout 2m"}],
 "points": 1,
},
{
 "id": 9, "title": "Repair and apply a Kustomize overlay", "category": DEP, "instance": "labs-control",
 "domain": "Application Deployment", "topics": ["Kustomize", "API deprecations"],
 "docs": [{"title": "Kustomize", "url": "https://kubernetes.io/docs/tasks/manage-kubernetes-objects/kustomization/"}, {"title": "Deprecated API Migration Guide", "url": "https://kubernetes.io/docs/reference/using-api/deprecation-guide/"}],
 "prompt": """<p>The base manifest under <code>/course/ckad/09/base</code> still uses a removed Deployment API version, and <code>selector</code> is missing. Repair the base for <code>apps/v1</code> so its selector matches <code>app: pulse-api</code>.</p>
<p>Then apply the overlay in <code>/course/ckad/09/overlay</code>. It sets namespace <code>ckad-kustomize</code>, two replicas, image tag <code>1.27</code>, and the label <code>env=prod</code>. The resulting Deployment is <code>pulse-api</code>.</p>""",
 "hints": ["An <code>apps/v1</code> Deployment requires a matching <code>spec.selector.matchLabels</code>.", "Apply with <code>kubectl apply -k /course/ckad/09/overlay</code>."],
 "solution": [{"title": "Update the base manifest", "text": "", "code": "python3 - <<'EOF'\nfrom pathlib import Path\np=Path('/course/ckad/09/base/deployment.yaml')\ns=p.read_text()\ns=s.replace('apiVersion: apps/v1beta1','apiVersion: apps/v1')\ns=s.replace('  replicas: 1\\n','  replicas: 1\\n  selector:\\n    matchLabels:\\n      app: pulse-api\\n')\np.write_text(s)\nEOF\nkubectl apply -k /course/ckad/09/overlay\nkubectl rollout status deployment/pulse-api -n ckad-kustomize"}],
 "points": 1,
},
{
 "id": 10, "title": "Give edge-gateway health probes", "category": OBS, "instance": "labs-control",
 "domain": "Application Observability and Maintenance", "topics": ["probes", "health checks"],
 "docs": [{"title": "Liveness, readiness and startup probes", "url": "https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/"}],
 "prompt": """<p>Deployment <code>edge-gateway</code> in <code>ckad-observe</code> serves three endpoints through its NGINX config: <code>/healthz</code>, <code>/ready</code> and <code>/live</code> on port 80.</p>
<p>Add all three probes to container <code>edge</code> using HTTP GET on port 80: a startup probe for <code>/healthz</code>, a readiness probe for <code>/ready</code>, and a liveness probe for <code>/live</code>. The Deployment must become Ready.</p>""",
 "hints": ["Put each probe under the container object's <code>startupProbe</code>, <code>readinessProbe</code> or <code>livenessProbe</code>.", "All three use <code>httpGet.path</code> and <code>httpGet.port: 80</code>."],
 "solution": [{"title": "Patch the probes", "text": "", "code": "kubectl patch deployment edge-gateway -n ckad-observe --type=json -p='[{\"op\":\"add\",\"path\":\"/spec/template/spec/containers/0/startupProbe\",\"value\":{\"httpGet\":{\"path\":\"/healthz\",\"port\":80},\"periodSeconds\":2,\"failureThreshold\":20}},{\"op\":\"add\",\"path\":\"/spec/template/spec/containers/0/readinessProbe\",\"value\":{\"httpGet\":{\"path\":\"/ready\",\"port\":80},\"periodSeconds\":5}},{\"op\":\"add\",\"path\":\"/spec/template/spec/containers/0/livenessProbe\",\"value\":{\"httpGet\":{\"path\":\"/live\",\"port\":80},\"periodSeconds\":10}}]'\nkubectl rollout status deployment/edge-gateway -n ckad-observe"}],
 "points": 1,
},
{
 "id": 11, "title": "Find the retry code in the logs", "category": OBS, "instance": "labs-control",
 "domain": "Application Observability and Maintenance", "topics": ["container logs", "kubectl logs"],
 "docs": [{"title": "Debug running Pods", "url": "https://kubernetes.io/docs/tasks/debug/debug-application/debug-running-pods/"}, {"title": "kubectl logs", "url": "https://kubernetes.io/docs/reference/kubectl/generated/kubectl_logs/"}],
 "prompt": """<p>Pod <code>batch-reader</code> in namespace <code>ckad-observe</code> is running and has emitted several log lines. Inspect its logs, find the warning's retry code, and write only that code (no spaces) to <code>/course/ckad/11/code.txt</code>.</p>""",
 "hints": ["Start with <code>kubectl logs batch-reader -n ckad-observe</code>.", "Look for the line with severity WARN."],
 "solution": [{"title": "Read the log and save the code", "text": "", "code": "kubectl logs batch-reader -n ckad-observe | grep WARN\nkubectl logs batch-reader -n ckad-observe | sed -n 's/.*code=\\([^ ]*\\).*/\\1/p' | tr -d '\\n' > /course/ckad/11/code.txt"}],
 "points": 1,
},
{
 "id": 12, "title": "Configure Storefront from ConfigMap and Secret", "category": ENV, "instance": "labs-control",
 "domain": "Application Environment, Configuration and Security", "topics": ["ConfigMap", "Secret", "environment variables", "volume mounts"],
 "docs": [{"title": "ConfigMaps", "url": "https://kubernetes.io/docs/concepts/configuration/configmap/"}, {"title": "Secrets", "url": "https://kubernetes.io/docs/concepts/configuration/secret/"}],
 "prompt": """<p>Deployment <code>storefront-api</code> in namespace <code>ckad-config</code> reads two values from its environment. ConfigMap <code>storefront-settings</code> exists; the discount code is in <code>/course/ckad/12/discount.txt</code>.</p>
<ol><li>Create Secret <code>storefront-secret</code> with key <code>DISCOUNT_CODE</code> containing the trimmed file value.</li>
<li>Patch the Deployment so container <code>api</code> gets <code>CURRENCY</code> from the ConfigMap key of that name and <code>DISCOUNT_CODE</code> from the Secret key of that name.</li>
<li>Mount the whole ConfigMap at <code>/etc/storefront-settings</code> (read-only).</li></ol>
<p>Keep the Deployment available.</p>""",
 "hints": ["<code>kubectl create secret generic ... --from-file=DISCOUNT_CODE=/course/ckad/12/discount.txt</code>.", "You can set the two environment variables explicitly with valueFrom, or use envFrom for the ConfigMap."],
 "solution": [{"title": "Create the Secret and patch the Deployment", "text": "", "code": "kubectl create secret generic storefront-secret -n ckad-config --from-file=DISCOUNT_CODE=/course/ckad/12/discount.txt --dry-run=client -o yaml | kubectl apply -f -\nkubectl patch deployment storefront-api -n ckad-config --type=json -p='[{\"op\":\"add\",\"path\":\"/spec/template/spec/volumes\",\"value\":[{\"name\":\"storefront-settings\",\"configMap\":{\"name\":\"storefront-settings\"}}]},{\"op\":\"add\",\"path\":\"/spec/template/spec/containers/0/env\",\"value\":[{\"name\":\"CURRENCY\",\"valueFrom\":{\"configMapKeyRef\":{\"name\":\"storefront-settings\",\"key\":\"CURRENCY\"}}},{\"name\":\"DISCOUNT_CODE\",\"valueFrom\":{\"secretKeyRef\":{\"name\":\"storefront-secret\",\"key\":\"DISCOUNT_CODE\"}}}]},{\"op\":\"add\",\"path\":\"/spec/template/spec/containers/0/volumeMounts\",\"value\":[{\"name\":\"storefront-settings\",\"mountPath\":\"/etc/storefront-settings\",\"readOnly\":true}]}]'\nkubectl rollout status deployment/storefront-api -n ckad-config"}],
 "points": 1,
},
{
 "id": 13, "title": "Harden the billing Pod identity", "category": ENV, "instance": "labs-control",
 "domain": "Application Environment, Configuration and Security", "topics": ["ServiceAccount", "SecurityContext", "least privilege"],
 "docs": [{"title": "Configure Service Accounts for Pods", "url": "https://kubernetes.io/docs/tasks/configure-pod-container/configure-service-account/"}, {"title": "Security Context", "url": "https://kubernetes.io/docs/tasks/configure-pod-container/security-context/"}],
 "prompt": """<p>Deployment <code>billing-api</code> in <code>ckad-security</code> must run with a reduced identity.</p>
<ul><li>Create ServiceAccount <code>billing-sa</code>.</li>
<li>Make the Pod use it and disable automatic service-account token mounting.</li>
<li>Pod-level security: <code>runAsNonRoot: true</code>, <code>runAsUser: 20001</code>.</li>
<li>Container <code>api</code>: <code>readOnlyRootFilesystem: true</code>, <code>allowPrivilegeEscalation: false</code>, drop all capabilities and use the <code>RuntimeDefault</code> seccomp profile.</li></ul>
<p>Keep the container running and the Deployment Ready.</p>""",
 "hints": ["<code>automountServiceAccountToken</code> is a Pod-spec field.", "seccompProfile is a securityContext field at Pod or container level."],
 "solution": [{"title": "Create the ServiceAccount and apply the security context", "text": "", "code": "kubectl create serviceaccount billing-sa -n ckad-security\nkubectl patch deployment billing-api -n ckad-security --type=merge -p '{\"spec\":{\"template\":{\"spec\":{\"serviceAccountName\":\"billing-sa\",\"automountServiceAccountToken\":false,\"securityContext\":{\"runAsNonRoot\":true,\"runAsUser\":20001},\"containers\":[{\"name\":\"api\",\"image\":\"busybox:1.36\",\"command\":[\"/bin/sh\",\"-c\",\"sleep 3600\"],\"securityContext\":{\"readOnlyRootFilesystem\":true,\"allowPrivilegeEscalation\":false,\"capabilities\":{\"drop\":[\"ALL\"]},\"seccompProfile\":{\"type\":\"RuntimeDefault\"}}}]}}}}'\nkubectl rollout status deployment/billing-api -n ckad-security"}],
 "points": 1,
},
{
 "id": 14, "title": "Budget a reporting Deployment", "category": ENV, "instance": "labs-control",
 "domain": "Application Environment, Configuration and Security", "topics": ["requests and limits", "ResourceQuota"],
 "docs": [{"title": "Resource Quotas", "url": "https://kubernetes.io/docs/concepts/policy/resource-quotas/"}, {"title": "Resource requests and limits", "url": "https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/"}],
 "prompt": """<p>In namespace <code>ckad-scale</code>, create ResourceQuota <code>team-budget</code> with hard limits <code>pods=6</code>, <code>requests.cpu=1</code>, <code>requests.memory=512Mi</code>, <code>limits.cpu=3</code> and <code>limits.memory=1Gi</code>.</p>
<p>Create Deployment <code>report-api</code> with 2 replicas and container <code>api</code> using <code>busybox:1.36</code> (run <code>sleep 3600</code>). Each Pod must request <code>100m</code> CPU and <code>64Mi</code> memory, and be limited to <code>300m</code> CPU and <code>128Mi</code> memory. It must become Ready under the quota.</p>""",
 "hints": ["Put <code>resources.requests</code> and <code>resources.limits</code> on the container.", "ResourceQuota keys for CPU and memory often use <code>requests.cpu</code> and <code>limits.memory</code>."],
 "solution": [{"title": "Create quota and Deployment", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: v1\nkind: ResourceQuota\nmetadata: {name: team-budget, namespace: ckad-scale}\nspec:\n  hard:\n    pods: \"6\"\n    requests.cpu: \"1\"\n    requests.memory: 512Mi\n    limits.cpu: \"3\"\n    limits.memory: 1Gi\n---\napiVersion: apps/v1\nkind: Deployment\nmetadata: {name: report-api, namespace: ckad-scale}\nspec:\n  replicas: 2\n  selector: {matchLabels: {app: report-api}}\n  template:\n    metadata: {labels: {app: report-api}}\n    spec:\n      containers:\n      - name: api\n        image: busybox:1.36\n        command: [\"/bin/sh\", \"-c\", \"sleep 3600\"]\n        resources:\n          requests: {cpu: 100m, memory: 64Mi}\n          limits: {cpu: 300m, memory: 128Mi}\nEOF\nkubectl rollout status deployment/report-api -n ckad-scale"}],
 "points": 1,
},
{
 "id": 15, "title": "Use a custom resource", "category": ENV, "instance": "labs-control",
 "domain": "Application Environment, Configuration and Security", "topics": ["CRD", "custom resources"],
 "docs": [{"title": "Custom Resources", "url": "https://kubernetes.io/docs/concepts/extend-kubernetes/api-extension/custom-resources/"}, {"title": "Extend the Kubernetes API with CRDs", "url": "https://kubernetes.io/docs/tasks/extend-kubernetes/custom-resources/custom-resource-definitions/"}],
 "prompt": """<p>The file <code>/course/ckad/15/widget-crd.yaml</code> defines the <code>Widget</code> resource in group <code>learning.labs</code>.</p>
<p>Install the CRD, wait for it to be Established, then create custom resource <code>signup-widget</code> in namespace <code>ckad-extend</code> with <code>spec.size: 3</code> and <code>spec.colour: gold</code>.</p>""",
 "hints": ["<code>kubectl apply -f /course/ckad/15/widget-crd.yaml</code>.", "The instance uses <code>apiVersion: learning.labs/v1</code> and <code>kind: Widget</code>."],
 "solution": [{"title": "Install the CRD and create the Widget", "text": "", "code": "kubectl apply -f /course/ckad/15/widget-crd.yaml\nkubectl wait --for=condition=Established crd/widgets.learning.labs --timeout=60s\ncat <<'EOF' | kubectl apply -f -\napiVersion: learning.labs/v1\nkind: Widget\nmetadata:\n  name: signup-widget\n  namespace: ckad-extend\nspec:\n  size: 3\n  colour: gold\nEOF"}],
 "points": 1,
},
{
 "id": 16, "title": "Publish the cafe through Ingress", "category": NET, "instance": "labs-control",
 "domain": "Services and Networking", "topics": ["Ingress", "Ingress controllers"],
 "docs": [{"title": "Ingress", "url": "https://kubernetes.io/docs/concepts/services-networking/ingress/"}],
 "prompt": """<p>Deployment <code>cafe</code> and Service <code>cafe</code> (port 80) are running in namespace <code>ckad-net</code>.</p>
<p>Create Ingress <code>cafe</code> in that namespace for host <code>cafe.labs.local</code>, path <code>/</code> with path type <code>Prefix</code>, sending traffic to Service <code>cafe</code> on port <code>80</code>. Use the cluster's <code>nginx</code> IngressClass. The host should return the cafe page through the ingress controller on NodePort <code>30080</code>.</p>""",
 "hints": ["Add <code>ingressClassName: nginx</code> or the equivalent annotation.", "Test with <code>curl -H 'Host: cafe.labs.local' http://127.0.0.1:30080/</code>."],
 "solution": [{"title": "Create the Ingress", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: networking.k8s.io/v1\nkind: Ingress\nmetadata:\n  name: cafe\n  namespace: ckad-net\nspec:\n  ingressClassName: nginx\n  rules:\n  - host: cafe.labs.local\n    http:\n      paths:\n      - path: /\n        pathType: Prefix\n        backend:\n          service:\n            name: cafe\n            port:\n              number: 80\nEOF"}],
 "points": 1,
},
{
 "id": 17, "title": "Restrict traffic to the backend", "category": NET, "instance": "labs-control",
 "domain": "Services and Networking", "topics": ["NetworkPolicy"],
 "docs": [{"title": "Network Policies", "url": "https://kubernetes.io/docs/concepts/services-networking/network-policies/"}],
 "prompt": """<p>Namespace <code>ckad-net</code> contains pods <code>frontend</code> (label <code>app=frontend</code>), <code>backend</code> (<code>app=backend</code>) and <code>outsider</code> (<code>app=outsider</code>). Service <code>backend</code> exposes the backend on TCP port 80.</p>
<p>Create NetworkPolicy <code>backend-allow-frontend</code> that selects the backend Pods and allows Ingress only from Pods labelled <code>app=frontend</code> on TCP port 80. Traffic from <code>outsider</code> must be blocked.</p>""",
 "hints": ["Set <code>policyTypes: [Ingress]</code> and use a <code>from</code> entry with a <code>podSelector</code>.", "NetworkPolicy only affects Pods selected by its own <code>podSelector</code>."],
 "solution": [{"title": "Apply the NetworkPolicy", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: networking.k8s.io/v1\nkind: NetworkPolicy\nmetadata:\n  name: backend-allow-frontend\n  namespace: ckad-net\nspec:\n  podSelector:\n    matchLabels:\n      app: backend\n  policyTypes: [Ingress]\n  ingress:\n  - from:\n    - podSelector:\n        matchLabels:\n          app: frontend\n    ports:\n    - protocol: TCP\n      port: 80\nEOF"}],
 "points": 1,
},
]
