"""Original CKAD B practice catalogue for K8s Learning Labs.

A second, independent 17-exercise CKAD practice set. Like the original CKAD
set (now shown as CKAD A) it maps to the publicly published CKAD domains and
uses only original wording and original lab assets.
"""

META = {
    "name": "K8s Learning Labs — CKAD B",
    "source": "Original CKAD B exercises for K8s Learning Labs, aligned to the public Linux Foundation CKAD competencies (Kubernetes v1.37).",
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
 "id": 1, "title": "Build the staged status image", "category": D, "instance": "labs-control",
 "domain": "Application Design and Build", "topics": ["container images", "multi-stage builds", "Deployment"],
 "docs": [
  {"title": "Images", "url": "https://kubernetes.io/docs/concepts/containers/images/"},
  {"title": "Build and run a multi-stage image", "url": "https://docs.docker.com/build/building/multi-stage/"},
  {"title": "Deployments", "url": "https://kubernetes.io/docs/concepts/workloads/controllers/deployment/"},
 ],
 "prompt": """<p>The status page source is in <code>/course/ckadb/01</code>. Its current Dockerfile is a single-stage build and does not meet the delivery requirements.</p>
<ul><li>Make a build stage named <code>builder</code> from <code>busybox:1.36</code> that writes <code>2.4.1</code> to <code>/out/version.txt</code>.</li>
<li>The final stage uses <code>busybox:1.36</code>, copies <code>index.html</code> to <code>/srv/index.html</code>, and copies the builder's <code>/out/version.txt</code> to <code>/srv/version.txt</code>.</li>
<li>The final image runs as UID <code>10002</code>, exposes port <code>9090</code>, carries label <code>org.opencontainers.image.version=2.4.1</code>, and starts <code>busybox httpd -f -p 9090 -h /srv</code>.</li>
<li>Build and push it as <code>registry.labs.local:5000/ckadb/status:v1</code>.</li>
<li>Create Deployment <code>status-api</code> in namespace <code>ckadb-build</code>: container <code>web</code>, that image, two replicas. It must become Ready.</li>
</ul>""",
 "hints": ["Use <code>FROM busybox:1.36 AS builder</code> and <code>COPY --from=builder …</code>.", "Remember <code>USER</code>, <code>EXPOSE</code> and <code>LABEL</code>; build and push from <code>/course/ckadb/01</code> with <code>sudo docker</code>."],
 "solution": [
  {"title": "Write the multi-stage Dockerfile and push the image", "text": "The builder produces /out/version.txt; the final stage copies it and index.html.", "code": "cat > /course/ckadb/01/Dockerfile <<'EOF'\nFROM busybox:1.36 AS builder\nRUN mkdir -p /out && echo 2.4.1 > /out/version.txt\nFROM busybox:1.36\nCOPY index.html /srv/index.html\nCOPY --from=builder /out/version.txt /srv/version.txt\nWORKDIR /srv\nUSER 10002\nEXPOSE 9090\nLABEL org.opencontainers.image.version=\"2.4.1\"\nCMD [\"busybox\", \"httpd\", \"-f\", \"-p\", \"9090\", \"-h\", \"/srv\"]\nEOF\ncd /course/ckadb/01 && sudo docker build -t registry.labs.local:5000/ckadb/status:v1 . && sudo docker push registry.labs.local:5000/ckadb/status:v1"},
  {"title": "Create the Deployment", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: status-api\n  namespace: ckadb-build\nspec:\n  replicas: 2\n  selector:\n    matchLabels: {app: status-api}\n  template:\n    metadata:\n      labels: {app: status-api}\n    spec:\n      containers:\n      - name: web\n        image: registry.labs.local:5000/ckadb/status:v1\n        ports:\n        - containerPort: 9090\nEOF\nkubectl rollout status deployment/status-api -n ckadb-build --timeout=120s"},
 ], "points": 1,
},
{
 "id": 2, "title": "Collect on every node with a DaemonSet", "category": D, "instance": "labs-control",
 "domain": "Application Design and Build", "topics": ["DaemonSet", "workload choice", "tolerations"],
 "docs": [
  {"title": "DaemonSets", "url": "https://kubernetes.io/docs/concepts/workloads/controllers/daemonset/"},
  {"title": "Taints and tolerations", "url": "https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/"},
 ],
 "prompt": """<p>Create DaemonSet <code>node-collector</code> in namespace <code>ckadb-patterns</code>.</p>
<ul><li>Container <code>collector</code> uses <code>busybox:1.36</code> and runs <code>sh -c 'while true; do echo collecting; sleep 30; done'</code>.</li>
<li>One Pod must run on <strong>every</strong> node in the cluster, including the control-plane node.</li>
<li>All of its Pods must be Ready.</li></ul>""",
 "hints": ["DaemonSets do not automatically tolerate the control-plane taint; add a toleration for <code>node-role.kubernetes.io/control-plane</code>.", "Give the Pod template a label and match it in the DaemonSet selector."],
 "solution": [
  {"title": "Create the DaemonSet with a control-plane toleration", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: apps/v1\nkind: DaemonSet\nmetadata:\n  name: node-collector\n  namespace: ckadb-patterns\nspec:\n  selector:\n    matchLabels: {app: node-collector}\n  template:\n    metadata:\n      labels: {app: node-collector}\n    spec:\n      tolerations:\n      - key: node-role.kubernetes.io/control-plane\n        operator: Exists\n        effect: NoSchedule\n      containers:\n      - name: collector\n        image: busybox:1.36\n        command: [\"/bin/sh\", \"-c\", \"while true; do echo collecting; sleep 30; done\"]\nEOF\nkubectl rollout status daemonset/node-collector -n ckadb-patterns --timeout=120s"},
 ], "points": 1,
},
{
 "id": 3, "title": "Run the three-completion batch import", "category": D, "instance": "labs-control",
 "domain": "Application Design and Build", "topics": ["Job", "completions", "parallelism"],
 "docs": [
  {"title": "Jobs", "url": "https://kubernetes.io/docs/concepts/workloads/controllers/job/"},
 ],
 "prompt": """<p>Create Job <code>batch-import</code> in namespace <code>ckadb-jobs</code>.</p>
<ul><li>Container <code>import</code> uses <code>busybox:1.36</code> and a command that prints <code>imported-batch</code> and exits successfully.</li>
<li>It must complete successfully <code>3</code> times, one at a time, with <code>backoffLimit: 2</code>.</li>
<li>The Job must end up Complete.</li></ul>""",
 "hints": ["The fields are <code>spec.completions</code>, <code>spec.parallelism</code> and <code>spec.backoffLimit</code>.", "Use <code>restartPolicy: Never</code> in the Job's Pod template."],
 "solution": [
  {"title": "Create the Job", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: batch/v1\nkind: Job\nmetadata:\n  name: batch-import\n  namespace: ckadb-jobs\nspec:\n  completions: 3\n  parallelism: 1\n  backoffLimit: 2\n  template:\n    spec:\n      restartPolicy: Never\n      containers:\n      - name: import\n        image: busybox:1.36\n        command: [\"/bin/sh\", \"-c\", \"echo imported-batch\"]\nEOF\nkubectl wait --for=condition=Complete job/batch-import -n ckadb-jobs --timeout=120s"},
 ], "points": 1,
},
{
 "id": 4, "title": "Give the reader a memory-backed scratch volume", "category": D, "instance": "labs-control",
 "domain": "Application Design and Build", "topics": ["ephemeral volumes", "emptyDir", "volumes"],
 "docs": [
  {"title": "Volumes", "url": "https://kubernetes.io/docs/concepts/storage/volumes/#emptydir"},
  {"title": "Resource management for Pods", "url": "https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/"},
 ],
 "prompt": """<p>Create Pod <code>proof-reader</code> in namespace <code>ckadb-patterns</code>.</p>
<ul><li>Container <code>reader</code> uses <code>busybox:1.36</code> and runs <code>sh -c 'echo draft > /scratch/note.txt; sleep 3600'</code>.</li>
<li>Mount an <code>emptyDir</code> named <code>scratch</code> at <code>/scratch</code>.</li>
<li>The volume must be backed by memory and limited to <code>64Mi</code>.</li></ul>""",
 "hints": ["<code>emptyDir</code> accepts <code>medium: Memory</code> and <code>sizeLimit</code>.", "Declare the volume under the Pod's <code>volumes</code> and mount it in the container."],
 "solution": [
  {"title": "Create the Pod", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: v1\nkind: Pod\nmetadata:\n  name: proof-reader\n  namespace: ckadb-patterns\nspec:\n  volumes:\n  - name: scratch\n    emptyDir:\n      medium: Memory\n      sizeLimit: 64Mi\n  containers:\n  - name: reader\n    image: busybox:1.36\n    command: [\"/bin/sh\", \"-c\", \"echo draft > /scratch/note.txt; sleep 3600\"]\n    volumeMounts:\n    - name: scratch\n      mountPath: /scratch\nEOF\nkubectl wait --for=condition=Ready pod/proof-reader -n ckadb-patterns --timeout=90s"},
 ], "points": 1,
},
{
 "id": 5, "title": "Roll the payments release back", "category": DEP, "instance": "labs-control",
 "domain": "Application Deployment", "topics": ["Deployment", "rollouts", "rollback"],
 "docs": [
  {"title": "Deployments — rolling back a Deployment", "url": "https://kubernetes.io/docs/concepts/workloads/controllers/deployment/#rolling-back-a-deployment"},
  {"title": "kubectl rollout", "url": "https://kubernetes.io/docs/reference/kubectl/generated/kubectl_rollout/"},
 ],
 "prompt": """<p>Deployment <code>payments</code> in namespace <code>ckadb-deploy</code> is on revision 2 with a newer image and two replicas. The update was bad.</p>
<p>Roll it back to <strong>revision 1</strong> with <code>kubectl rollout undo</code>, keep two replicas, and wait until it is Ready again.</p>""",
 "hints": ["<code>kubectl rollout history deployment/payments -n ckadb-deploy</code> shows the revisions.", "<code>kubectl rollout undo deployment/payments -n ckadb-deploy --to-revision=1</code>."],
 "solution": [
  {"title": "Undo the rollout to revision 1", "text": "", "code": "kubectl rollout undo deployment/payments -n ckadb-deploy --to-revision=1\nkubectl rollout status deployment/payments -n ckadb-deploy --timeout=120s"},
 ], "points": 1,
},
{
 "id": 6, "title": "Install the pulse chart with Helm overrides", "category": DEP, "instance": "labs-control",
 "domain": "Application Deployment", "topics": ["Helm", "values", "releases"],
 "docs": [
  {"title": "Helm install", "url": "https://helm.sh/docs/helm/helm_install/"},
  {"title": "Helm charts", "url": "https://helm.sh/docs/topics/charts/"},
 ],
 "prompt": """<p>The chart at <code>/course/ckadb/06/pulse</code> renders Deployment <code>pulse</code> and Service <code>pulse</code>.</p>
<ul><li>Install it as release <code>pulse</code> in namespace <code>ckadb-helm</code> with <code>replicaCount=3</code> and image tag <code>1.31-alpine</code>.</li>
<li>All three replicas must be Ready.</li></ul>
<p>The chart defaults to one replica and tag <code>1.30-alpine</code>; override them with Helm values rather than editing the chart.</p>""",
 "hints": ["Use <code>helm install pulse /course/ckadb/06/pulse -n ckadb-helm --set replicaCount=3 --set image.tag=1.31-alpine</code>.", "The image tag value needs to override <code>image.tag</code>."],
 "solution": [
  {"title": "Install or upgrade the release with overridden values", "text": "", "code": "helm upgrade --install pulse /course/ckadb/06/pulse -n ckadb-helm --create-namespace --set replicaCount=3 --set image.tag=1.31-alpine --wait --timeout 2m\nkubectl rollout status deployment/pulse -n ckadb-helm --timeout=120s"},
 ], "points": 1,
},
{
 "id": 7, "title": "Finish the cyan Kustomize overlay", "category": DEP, "instance": "labs-control",
 "domain": "Application Deployment", "topics": ["Kustomize", "overlays", "image transforms"],
 "docs": [
  {"title": "Kustomize", "url": "https://kubernetes.io/docs/tasks/manage-kubernetes-objects/kustomization/"},
  {"title": "kubectl kustomize", "url": "https://kubernetes.io/docs/reference/kubectl/generated/kubectl_kustomize/"},
 ],
 "prompt": """<p><code>/course/ckadb/07/base</code> defines Deployment <code>web</code>. Complete the overlay in <code>/course/ckadb/07/overlay/kustomization.yaml</code> so that kustomize renders:</p>
<ul><li>a Deployment named <code>cyan-web</code> in namespace <code>ckadb-deploy</code>,</li>
<li><code>2</code> replicas, image <code>nginx:1.31-alpine</code>, and label <code>tier: cyan</code> on its resources.</li></ul>
<p>Apply the overlay and wait for the Deployment to be Ready.</p>""",
 "hints": ["Add <code>namespace</code>, <code>namePrefix: cyan-</code>, a <code>replicas</code> entry for <code>web</code>, an <code>images</code> entry and <code>commonLabels</code>.", "Apply with <code>kubectl apply -k /course/ckadb/07/overlay</code>."],
 "solution": [
  {"title": "Complete the overlay and apply it", "text": "", "code": "cat > /course/ckadb/07/overlay/kustomization.yaml <<'EOF'\nresources:\n- ../base\nnamespace: ckadb-deploy\nnamePrefix: cyan-\nreplicas:\n- name: web\n  count: 2\nimages:\n- name: nginx\n  newTag: \"1.31-alpine\"\ncommonLabels:\n  tier: cyan\nEOF\nkubectl apply -k /course/ckadb/07/overlay\nkubectl rollout status deployment/cyan-web -n ckadb-deploy --timeout=120s"},
 ], "points": 1,
},
{
 "id": 8, "title": "Give the slow API a startup probe", "category": OBS, "instance": "labs-control",
 "domain": "Application Observability and Maintenance", "topics": ["probes", "startupProbe", "readinessProbe"],
 "docs": [
  {"title": "Configure liveness, readiness and startup probes", "url": "https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/"},
 ],
 "prompt": """<p>Deployment <code>slow-api</code> in namespace <code>ckadb-observe</code> serves <code>/healthz</code> and <code>/ready</code> on port <code>8080</code>, but its container sleeps 15 seconds before starting the web server.</p>
<p>Add to container <code>web</code>:</p>
<ul><li>a <code>startupProbe</code> HTTP GET <code>/healthz</code> on port <code>8080</code> every 2 seconds, tolerating up to 12 failures, and</li>
<li>a <code>readinessProbe</code> HTTP GET <code>/ready</code> on port <code>8080</code>.</li></ul>
<p>The Deployment must become Ready and the container must not restart.</p>""",
 "hints": ["<code>startupProbe.failureThreshold</code> should be 12 with <code>periodSeconds: 2</code>.", "Patch both probes into container 0 with a JSON patch."],
 "solution": [
  {"title": "Patch the startup and readiness probes", "text": "", "code": "kubectl patch deployment slow-api -n ckadb-observe --type=json -p='[{\"op\":\"add\",\"path\":\"/spec/template/spec/containers/0/startupProbe\",\"value\":{\"httpGet\":{\"path\":\"/healthz\",\"port\":8080},\"periodSeconds\":2,\"failureThreshold\":12}},{\"op\":\"add\",\"path\":\"/spec/template/spec/containers/0/readinessProbe\",\"value\":{\"httpGet\":{\"path\":\"/ready\",\"port\":8080},\"periodSeconds\":5}}]'\nkubectl rollout status deployment/slow-api -n ckadb-observe --timeout=180s"},
 ], "points": 1,
},
{
 "id": 9, "title": "Diagnose the pricing worker crash", "category": OBS, "instance": "labs-control",
 "domain": "Application Observability and Maintenance", "topics": ["debugging", "container logs", "events"],
 "docs": [
  {"title": "Debug Pods", "url": "https://kubernetes.io/docs/tasks/debug/debug-application/debug-pods/"},
  {"title": "Debug running Pods", "url": "https://kubernetes.io/docs/tasks/debug/debug-application/debug-running-pod/"},
 ],
 "prompt": """<p>Deployment <code>pricing-worker</code> in namespace <code>ckadb-observe</code> is in CrashLoopBackOff. Its ConfigMap <code>pricing-config</code> is mounted at <code>/etc/pricing</code>, but the container command points at a file that does not exist there.</p>
<p>Inspect the events and the container's previous logs, then repair the container command of <code>pricing-worker</code> so it prints the contents of <code>/etc/pricing/config.yaml</code> and then sleeps for 3600 seconds. The Deployment must become Ready and the container must stop restarting.</p>""",
 "hints": ["<code>kubectl describe pod</code> / <code>kubectl logs --previous</code> shows the missing file name.", "The correct path is <code>/etc/pricing/config.yaml</code> — check the ConfigMap keys."],
 "solution": [
  {"title": "Fix the container command", "text": "", "code": "kubectl patch deployment pricing-worker -n ckadb-observe --type=json -p='[{\"op\":\"replace\",\"path\":\"/spec/template/spec/containers/0/command\",\"value\":[\"/bin/sh\",\"-c\",\"cat /etc/pricing/config.yaml && sleep 3600\"]}]'\nkubectl rollout status deployment/pricing-worker -n ckadb-observe --timeout=120s"},
 ], "points": 1,
},
{
 "id": 10, "title": "Replace the retired CronJob API", "category": OBS, "instance": "labs-control",
 "domain": "Application Observability and Maintenance", "topics": ["API deprecations", "CronJob"],
 "docs": [
  {"title": "Kubernetes Deprecation Policy", "url": "https://kubernetes.io/docs/reference/using-api/deprecation-policy/"},
  {"title": "CronJobs", "url": "https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/"},
 ],
 "prompt": """<p>The manifest at <code>/course/ckadb/10/cronjob.yaml</code> still declares <code>apiVersion: batch/v1beta1</code>, which this cluster no longer serves.</p>
<p>Rewrite the manifest to the supported API version, then apply it as CronJob <code>nightly-digest</code> in namespace <code>ckadb-observe</code>:</p>
<ul><li>schedule <code>0 3 * * *</code>,</li>
<li>container <code>digest</code>, image <code>busybox:1.36</code>, command <code>echo daily-digest</code>.</li></ul>""",
 "hints": ["The stable API is <code>batch/v1</code>.", "Update the file then <code>kubectl apply -f /course/ckadb/10/cronjob.yaml</code>; confirm with <code>kubectl get cronjob nightly-digest -n ckadb-observe</code>."],
 "solution": [
  {"title": "Update the apiVersion and apply the CronJob", "text": "", "code": "sed -i 's#apiVersion: batch/v1beta1#apiVersion: batch/v1#' /course/ckadb/10/cronjob.yaml\nkubectl apply -f /course/ckadb/10/cronjob.yaml"},
 ], "points": 1,
},
{
 "id": 11, "title": "Load the notifier settings with envFrom", "category": ENV, "instance": "labs-control",
 "domain": "Application Environment, Configuration and Security", "topics": ["ConfigMap", "Secrets", "envFrom"],
 "docs": [
  {"title": "Configure a Pod to use a ConfigMap", "url": "https://kubernetes.io/docs/tasks/configure-pod-container/configure-pod-configmap/"},
  {"title": "Using Secrets as environment variables", "url": "https://kubernetes.io/docs/concepts/configuration/secret/#using-secrets-as-environment-variables"},
 ],
 "prompt": """<p>The file <code>/course/ckadb/11/settings.env</code> contains the notifier configuration.</p>
<ol><li>Create ConfigMap <code>notifier-settings</code> in namespace <code>ckadb-config</code> from that file (keys <code>SMTP_HOST</code>, <code>SMTP_PORT</code>, <code>FROM_ADDRESS</code>).</li>
<li>Patch Deployment <code>notifier</code> so container <code>app</code> loads <strong>all</strong> keys from ConfigMap <code>notifier-settings</code> and from the existing Secret <code>notifier-credentials</code> through <code>envFrom</code>.</li>
<li>The Deployment must stay Ready.</li></ol>""",
 "hints": ["<code>kubectl create configmap notifier-settings -n ckadb-config --from-env-file=/course/ckadb/11/settings.env</code>.", "Add an <code>envFrom</code> list with a <code>configMapRef</code> and a <code>secretRef</code>."],
 "solution": [
  {"title": "Create the ConfigMap and patch envFrom", "text": "", "code": "kubectl create configmap notifier-settings -n ckadb-config --from-env-file=/course/ckadb/11/settings.env --dry-run=client -o yaml | kubectl apply -f -\nkubectl patch deployment notifier -n ckadb-config --type=json -p='[{\"op\":\"add\",\"path\":\"/spec/template/spec/containers/0/envFrom\",\"value\":[{\"configMapRef\":{\"name\":\"notifier-settings\"}},{\"secretRef\":{\"name\":\"notifier-credentials\"}}]}]'\nkubectl rollout status deployment/notifier -n ckadb-config --timeout=120s"},
 ], "points": 1,
},
{
 "id": 12, "title": "Apply team defaults with a LimitRange", "category": ENV, "instance": "labs-control",
 "domain": "Application Environment, Configuration and Security", "topics": ["requests, limits, quotas", "LimitRange"],
 "docs": [
  {"title": "Limit Ranges", "url": "https://kubernetes.io/docs/concepts/policy/limit-range/"},
  {"title": "Resource quotas and limits", "url": "https://kubernetes.io/docs/concepts/policy/resource-quotas/"},
 ],
 "prompt": """<p>In namespace <code>ckadb-config</code>, create LimitRange <code>team-defaults</code> with type <code>Container</code> so that a container without resources:</p>
<ul><li>requests <code>100m</code> CPU and <code>64Mi</code> memory by default, and</li>
<li>is limited to <code>300m</code> CPU and <code>128Mi</code> memory by default.</li></ul>
<p>Then create Deployment <code>tiny-api</code> in that namespace with 2 replicas, container <code>api</code>, image <code>busybox:1.36</code>, command <code>sleep 3600</code> — and <strong>no</strong> <code>resources</code> block. The created Pods must show the default requests/limits from the LimitRange and be Ready.</p>""",
 "hints": ["LimitRange fields are <code>spec.limits[].default</code> and <code>spec.limits[].defaultRequest</code>.", "After the Pods are created inspect them with <code>kubectl get pod -o jsonpath=…</code>."],
 "solution": [
  {"title": "Create the LimitRange and the Deployment", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: v1\nkind: LimitRange\nmetadata:\n  name: team-defaults\n  namespace: ckadb-config\nspec:\n  limits:\n  - type: Container\n    default:\n      cpu: 300m\n      memory: 128Mi\n    defaultRequest:\n      cpu: 100m\n      memory: 64Mi\n---\napiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: tiny-api\n  namespace: ckadb-config\nspec:\n  replicas: 2\n  selector:\n    matchLabels: {app: tiny-api}\n  template:\n    metadata:\n      labels: {app: tiny-api}\n    spec:\n      containers:\n      - name: api\n        image: busybox:1.36\n        command: [\"sh\", \"-c\", \"sleep 3600\"]\nEOF\nkubectl rollout status deployment/tiny-api -n ckadb-config --timeout=120s"},
 ], "points": 1,
},
{
 "id": 13, "title": "Let a ServiceAccount read Pods", "category": ENV, "instance": "labs-control",
 "domain": "Application Environment, Configuration and Security", "topics": ["ServiceAccounts", "RBAC", "authorization"],
 "docs": [
  {"title": "Using RBAC Authorization", "url": "https://kubernetes.io/docs/reference/access-authn-authz/rbac/"},
  {"title": "Service Accounts", "url": "https://kubernetes.io/docs/concepts/security/service-accounts/"},
 ],
 "prompt": """<p>Create ServiceAccount <code>pod-reader</code> in namespace <code>ckadb-security</code>. Grant it read-only access to Pods in that namespace through Role <code>pod-reader-role</code> (verbs <code>get</code>, <code>list</code>, <code>watch</code>) and RoleBinding <code>pod-reader-binding</code>. No other permissions are requested.</p>
<p>Verify with <code>kubectl auth can-i list pods -n ckadb-security --as=system:serviceaccount:ckadb-security:pod-reader</code>.</p>""",
 "hints": ["Role rules: <code>apiGroups: [\"\"]</code>, <code>resources: [\"pods\"]</code>, the three read verbs.", "The RoleBinding subject is a ServiceAccount in namespace ckadb-security."],
 "solution": [
  {"title": "Create the ServiceAccount, Role and RoleBinding", "text": "", "code": "kubectl create serviceaccount pod-reader -n ckadb-security\ncat <<'EOF' | kubectl apply -f -\napiVersion: rbac.authorization.k8s.io/v1\nkind: Role\nmetadata:\n  name: pod-reader-role\n  namespace: ckadb-security\nrules:\n- apiGroups: [\"\"]\n  resources: [\"pods\"]\n  verbs: [\"get\", \"list\", \"watch\"]\n---\napiVersion: rbac.authorization.k8s.io/v1\nkind: RoleBinding\nmetadata:\n  name: pod-reader-binding\n  namespace: ckadb-security\nroleRef:\n  apiGroup: rbac.authorization.k8s.io\n  kind: Role\n  name: pod-reader-role\nsubjects:\n- kind: ServiceAccount\n  name: pod-reader\n  namespace: ckadb-security\nEOF\nkubectl auth can-i list pods -n ckadb-security --as=system:serviceaccount:ckadb-security:pod-reader"},
 ], "points": 1,
},
{
 "id": 14, "title": "Give the token client its Secret", "category": ENV, "instance": "labs-control",
 "domain": "Application Environment, Configuration and Security", "topics": ["Secrets", "volumes", "environment variables"],
 "docs": [
  {"title": "Secrets", "url": "https://kubernetes.io/docs/concepts/configuration/secret/"},
  {"title": "Configure a Pod to use a Secret", "url": "https://kubernetes.io/docs/tasks/inject-data-application/distribute-credentials-secure/"},
 ],
 "prompt": """<p>Create Secret <code>api-token</code> in namespace <code>ckadb-security</code> from <code>/course/ckadb/14/token.txt</code> with key <code>token</code> (use the trimmed file value).</p>
<p>Patch Deployment <code>token-client</code> so container <code>app</code> has:</p>
<ul><li>environment variable <code>API_TOKEN</code> from that Secret key, and</li>
<li>the Secret mounted read-only at <code>/etc/apitoken</code> with file mode <code>0400</code>.</li></ul>
<p>The Deployment must stay Ready.</p>""",
 "hints": ["<code>kubectl create secret generic api-token -n ckadb-security --from-file=token=/course/ckadb/14/token.txt</code>.", "For the volume, set <code>secret.secretName</code> and the volume's <code>defaultMode: 256</code> (0400 octal = 256 decimal)."],
 "solution": [
  {"title": "Create the Secret and patch the Deployment", "text": "", "code": "kubectl create secret generic api-token -n ckadb-security --from-file=token=/course/ckadb/14/token.txt --dry-run=client -o yaml | kubectl apply -f -\nkubectl patch deployment token-client -n ckadb-security --type=json -p='[{\"op\":\"add\",\"path\":\"/spec/template/spec/containers/0/env\",\"value\":[{\"name\":\"API_TOKEN\",\"valueFrom\":{\"secretKeyRef\":{\"name\":\"api-token\",\"key\":\"token\"}}}]},{\"op\":\"add\",\"path\":\"/spec/template/spec/volumes\",\"value\":[{\"name\":\"apitoken\",\"secret\":{\"secretName\":\"api-token\",\"defaultMode\":256}}]},{\"op\":\"add\",\"path\":\"/spec/template/spec/containers/0/volumeMounts\",\"value\":[{\"name\":\"apitoken\",\"mountPath\":\"/etc/apitoken\",\"readOnly\":true}]}]'\nkubectl rollout status deployment/token-client -n ckadb-security --timeout=120s"},
 ], "points": 1,
},
{
 "id": 15, "title": "Repair the report Service", "category": NET, "instance": "labs-control",
 "domain": "Services and Networking", "topics": ["Service", "selectors", "endpoints", "troubleshooting"],
 "docs": [
  {"title": "Services", "url": "https://kubernetes.io/docs/concepts/services-networking/service/"},
  {"title": "Debug Services", "url": "https://kubernetes.io/docs/tasks/debug/debug-application/debug-service/"},
 ],
 "prompt": """<p>Deployment <code>report</code> (container <code>web</code>, port 80) and Deployment <code>client</code> exist in namespace <code>ckadb-net</code>. Service <code>report</code> has no Endpoints, so requests from <code>client</code> to <code>report.ckadb-net.svc.cluster.local</code> fail.</p>
<p>Fix Service <code>report</code> (its selector and/or targetPort) so requests succeed. Do not change the Deployment's port.</p>""",
 "hints": ["Compare <code>kubectl get endpoints report -n ckadb-net</code> with the Pod labels and container port.", "<code>kubectl get service report -n ckadb-net -o yaml</code> shows the wrong selector and targetPort."],
 "solution": [
  {"title": "Fix the Service selector and targetPort", "text": "", "code": "kubectl patch service report -n ckadb-net --type=merge -p '{\"spec\":{\"selector\":{\"app\":\"report\"},\"ports\":[{\"name\":\"http\",\"port\":80,\"targetPort\":80}]}}'\nkubectl get endpoints report -n ckadb-net\nkubectl exec deployment/client -n ckadb-net -- wget -q -T 3 -O - http://report.ckadb-net.svc.cluster.local/ | head -3"},
 ], "points": 1,
},
{
 "id": 16, "title": "Lock down outbound traffic with an egress policy", "category": NET, "instance": "labs-control",
 "domain": "Services and Networking", "topics": ["NetworkPolicy", "egress"],
 "docs": [
  {"title": "Network Policies", "url": "https://kubernetes.io/docs/concepts/services-networking/network-policies/"},
 ],
 "prompt": """<p>In namespace <code>ckadb-net</code>, create NetworkPolicy <code>strict-egress</code> selecting Pods labelled <code>app=strict-client</code> and applying to <strong>Egress</strong> only.</p>
<ul><li>Allow egress to the namespace labelled <code>kubernetes.io/metadata.name=kube-system</code> on UDP and TCP port <code>53</code> (DNS).</li>
<li>Allow egress to Pods labelled <code>app=report</code> on TCP port <code>80</code>.</li>
<li>All other egress must be denied.</li></ul>
<p>From the <code>strict-client</code> Pod, DNS lookups and HTTP to <code>report</code> must still work; HTTP to <code>decoy</code> must fail.</p>""",
 "hints": ["Use one egress rule for DNS (namespaceSelector) and one for the report Pods (podSelector).", "Set <code>policyTypes: [\"Egress\"]</code> in the spec."],
 "solution": [
  {"title": "Create the egress NetworkPolicy", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: networking.k8s.io/v1\nkind: NetworkPolicy\nmetadata:\n  name: strict-egress\n  namespace: ckadb-net\nspec:\n  podSelector:\n    matchLabels: {app: strict-client}\n  policyTypes: [\"Egress\"]\n  egress:\n  - to:\n    - namespaceSelector:\n        matchLabels:\n          kubernetes.io/metadata.name: kube-system\n    ports:\n    - protocol: UDP\n      port: 53\n    - protocol: TCP\n      port: 53\n  - to:\n    - podSelector:\n        matchLabels: {app: report}\n    ports:\n    - protocol: TCP\n      port: 80\nEOF\nkubectl exec deployment/strict-client -n ckadb-net -- nslookup report.ckadb-net.svc.cluster.local"},
 ], "points": 1,
},
{
 "id": 17, "title": "Split the portal with path-based Ingress", "category": NET, "instance": "labs-control",
 "domain": "Services and Networking", "topics": ["Ingress", "path routing"],
 "docs": [
  {"title": "Ingress", "url": "https://kubernetes.io/docs/concepts/services-networking/ingress/"},
  {"title": "Ingress path types", "url": "https://kubernetes.io/docs/concepts/services-networking/ingress/#path-types"},
 ],
 "prompt": """<p>Deployments and Services <code>shop</code> and <code>support</code> are running in namespace <code>ckadb-net</code> (each serves an index page on port 80).</p>
<p>Create Ingress <code>portal</code> in that namespace with IngressClass <code>nginx</code> and host <code>portal.labs.local</code>:</p>
<ul><li>path <code>/</code> (Prefix) → Service <code>shop</code> port <code>80</code>;</li>
<li>path <code>/support</code> (Prefix) → Service <code>support</code> port <code>80</code>.</li></ul>
<p>The support app serves its page only at <code>/</code>, so use the nginx annotation <code>nginx.ingress.kubernetes.io/rewrite-target: /</code> to rewrite the request path before it reaches the Service.</p>
<p>Through the ingress controller on NodePort <code>30080</code>, <code>/</code> must return the shop page and <code>/support</code> must return the support page.</p>""",
 "hints": ["Put the <code>/support</code> path before <code>/</code> is not required for nginx, but both belong in the same rule and host.", "Test with <code>curl -H 'Host: portal.labs.local' http://127.0.0.1:30080/support</code>."],
 "solution": [
  {"title": "Create the two-path Ingress", "text": "", "code": "cat <<'EOF' | kubectl apply -f -\napiVersion: networking.k8s.io/v1\nkind: Ingress\nmetadata:\n  name: portal\n  namespace: ckadb-net\n  annotations:\n    nginx.ingress.kubernetes.io/rewrite-target: /\nspec:\n  ingressClassName: nginx\n  rules:\n  - host: portal.labs.local\n    http:\n      paths:\n      - path: /support\n        pathType: Prefix\n        backend:\n          service:\n            name: support\n            port:\n              number: 80\n      - path: /\n        pathType: Prefix\n        backend:\n          service:\n            name: shop\n            port:\n              number: 80\nEOF\ncurl -s -H 'Host: portal.labs.local' http://127.0.0.1:30080/ | head -2"},
 ], "points": 1,
},
]
