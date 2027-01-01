# CKAD B — worked solutions

Original solutions for the K8s Learning Labs exercises. Try the task first;
then compare one valid approach. Equivalent valid answers may exist.

## 01 · Build the staged status image

<p>The status page source is in <code>/course/ckadb/01</code>. Its current Dockerfile is a single-stage build and does not meet the delivery requirements.</p>
<ul><li>Make a build stage named <code>builder</code> from <code>busybox:1.36</code> that writes <code>2.4.1</code> to <code>/out/version.txt</code>.</li>
<li>The final stage uses <code>busybox:1.36</code>, copies <code>index.html</code> to <code>/srv/index.html</code>, and copies the builder's <code>/out/version.txt</code> to <code>/srv/version.txt</code>.</li>
<li>The final image runs as UID <code>10002</code>, exposes port <code>9090</code>, carries label <code>org.opencontainers.image.version=2.4.1</code>, and starts <code>busybox httpd -f -p 9090 -h /srv</code>.</li>
<li>Build and push it as <code>registry.labs.local:5000/ckadb/status:v1</code>.</li>
<li>Create Deployment <code>status-api</code> in namespace <code>ckadb-build</code>: container <code>web</code>, that image, two replicas. It must become Ready.</li>
</ul>

### Write the multi-stage Dockerfile and push the image

The builder produces /out/version.txt; the final stage copies it and index.html.

```bash
cat > /course/ckadb/01/Dockerfile <<'EOF'
FROM busybox:1.36 AS builder
RUN mkdir -p /out && echo 2.4.1 > /out/version.txt
FROM busybox:1.36
COPY index.html /srv/index.html
COPY --from=builder /out/version.txt /srv/version.txt
WORKDIR /srv
USER 10002
EXPOSE 9090
LABEL org.opencontainers.image.version="2.4.1"
CMD ["busybox", "httpd", "-f", "-p", "9090", "-h", "/srv"]
EOF
cd /course/ckadb/01 && sudo docker build -t registry.labs.local:5000/ckadb/status:v1 . && sudo docker push registry.labs.local:5000/ckadb/status:v1
```

### Create the Deployment

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: apps/v1
kind: Deployment
metadata:
  name: status-api
  namespace: ckadb-build
spec:
  replicas: 2
  selector:
    matchLabels: {app: status-api}
  template:
    metadata:
      labels: {app: status-api}
    spec:
      containers:
      - name: web
        image: registry.labs.local:5000/ckadb/status:v1
        ports:
        - containerPort: 9090
EOF
kubectl rollout status deployment/status-api -n ckadb-build --timeout=120s
```

---

## 02 · Collect on every node with a DaemonSet

<p>Create DaemonSet <code>node-collector</code> in namespace <code>ckadb-patterns</code>.</p>
<ul><li>Container <code>collector</code> uses <code>busybox:1.36</code> and runs <code>sh -c 'while true; do echo collecting; sleep 30; done'</code>.</li>
<li>One Pod must run on <strong>every</strong> node in the cluster, including the control-plane node.</li>
<li>All of its Pods must be Ready.</li></ul>

### Create the DaemonSet with a control-plane toleration

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: apps/v1
kind: DaemonSet
metadata:
  name: node-collector
  namespace: ckadb-patterns
spec:
  selector:
    matchLabels: {app: node-collector}
  template:
    metadata:
      labels: {app: node-collector}
    spec:
      tolerations:
      - key: node-role.kubernetes.io/control-plane
        operator: Exists
        effect: NoSchedule
      containers:
      - name: collector
        image: busybox:1.36
        command: ["/bin/sh", "-c", "while true; do echo collecting; sleep 30; done"]
EOF
kubectl rollout status daemonset/node-collector -n ckadb-patterns --timeout=120s
```

---

## 03 · Run the three-completion batch import

<p>Create Job <code>batch-import</code> in namespace <code>ckadb-jobs</code>.</p>
<ul><li>Container <code>import</code> uses <code>busybox:1.36</code> and a command that prints <code>imported-batch</code> and exits successfully.</li>
<li>It must complete successfully <code>3</code> times, one at a time, with <code>backoffLimit: 2</code>.</li>
<li>The Job must end up Complete.</li></ul>

### Create the Job

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: batch/v1
kind: Job
metadata:
  name: batch-import
  namespace: ckadb-jobs
spec:
  completions: 3
  parallelism: 1
  backoffLimit: 2
  template:
    spec:
      restartPolicy: Never
      containers:
      - name: import
        image: busybox:1.36
        command: ["/bin/sh", "-c", "echo imported-batch"]
EOF
kubectl wait --for=condition=Complete job/batch-import -n ckadb-jobs --timeout=120s
```

---

## 04 · Give the reader a memory-backed scratch volume

<p>Create Pod <code>proof-reader</code> in namespace <code>ckadb-patterns</code>.</p>
<ul><li>Container <code>reader</code> uses <code>busybox:1.36</code> and runs <code>sh -c 'echo draft > /scratch/note.txt; sleep 3600'</code>.</li>
<li>Mount an <code>emptyDir</code> named <code>scratch</code> at <code>/scratch</code>.</li>
<li>The volume must be backed by memory and limited to <code>64Mi</code>.</li></ul>

### Create the Pod

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata:
  name: proof-reader
  namespace: ckadb-patterns
spec:
  volumes:
  - name: scratch
    emptyDir:
      medium: Memory
      sizeLimit: 64Mi
  containers:
  - name: reader
    image: busybox:1.36
    command: ["/bin/sh", "-c", "echo draft > /scratch/note.txt; sleep 3600"]
    volumeMounts:
    - name: scratch
      mountPath: /scratch
EOF
kubectl wait --for=condition=Ready pod/proof-reader -n ckadb-patterns --timeout=90s
```

---

## 05 · Roll the payments release back

<p>Deployment <code>payments</code> in namespace <code>ckadb-deploy</code> is on revision 2 with a newer image and two replicas. The update was bad.</p>
<p>Roll it back to <strong>revision 1</strong> with <code>kubectl rollout undo</code>, keep two replicas, and wait until it is Ready again.</p>

### Undo the rollout to revision 1

```bash
kubectl rollout undo deployment/payments -n ckadb-deploy --to-revision=1
kubectl rollout status deployment/payments -n ckadb-deploy --timeout=120s
```

---

## 06 · Install the pulse chart with Helm overrides

<p>The chart at <code>/course/ckadb/06/pulse</code> renders Deployment <code>pulse</code> and Service <code>pulse</code>.</p>
<ul><li>Install it as release <code>pulse</code> in namespace <code>ckadb-helm</code> with <code>replicaCount=3</code> and image tag <code>1.31-alpine</code>.</li>
<li>All three replicas must be Ready.</li></ul>
<p>The chart defaults to one replica and tag <code>1.30-alpine</code>; override them with Helm values rather than editing the chart.</p>

### Install or upgrade the release with overridden values

```bash
helm upgrade --install pulse /course/ckadb/06/pulse -n ckadb-helm --create-namespace --set replicaCount=3 --set image.tag=1.31-alpine --wait --timeout 2m
kubectl rollout status deployment/pulse -n ckadb-helm --timeout=120s
```

---

## 07 · Finish the cyan Kustomize overlay

<p><code>/course/ckadb/07/base</code> defines Deployment <code>web</code>. Complete the overlay in <code>/course/ckadb/07/overlay/kustomization.yaml</code> so that kustomize renders:</p>
<ul><li>a Deployment named <code>cyan-web</code> in namespace <code>ckadb-deploy</code>,</li>
<li><code>2</code> replicas, image <code>nginx:1.31-alpine</code>, and label <code>tier: cyan</code> on its resources.</li></ul>
<p>Apply the overlay and wait for the Deployment to be Ready.</p>

### Complete the overlay and apply it

```bash
cat > /course/ckadb/07/overlay/kustomization.yaml <<'EOF'
resources:
- ../base
namespace: ckadb-deploy
namePrefix: cyan-
replicas:
- name: web
  count: 2
images:
- name: nginx
  newTag: "1.31-alpine"
commonLabels:
  tier: cyan
EOF
kubectl apply -k /course/ckadb/07/overlay
kubectl rollout status deployment/cyan-web -n ckadb-deploy --timeout=120s
```

---

## 08 · Give the slow API a startup probe

<p>Deployment <code>slow-api</code> in namespace <code>ckadb-observe</code> serves <code>/healthz</code> and <code>/ready</code> on port <code>8080</code>, but its container sleeps 15 seconds before starting the web server.</p>
<p>Add to container <code>web</code>:</p>
<ul><li>a <code>startupProbe</code> HTTP GET <code>/healthz</code> on port <code>8080</code> every 2 seconds, tolerating up to 12 failures, and</li>
<li>a <code>readinessProbe</code> HTTP GET <code>/ready</code> on port <code>8080</code>.</li></ul>
<p>The Deployment must become Ready and the container must not restart.</p>

### Patch the startup and readiness probes

```bash
kubectl patch deployment slow-api -n ckadb-observe --type=json -p='[{"op":"add","path":"/spec/template/spec/containers/0/startupProbe","value":{"httpGet":{"path":"/healthz","port":8080},"periodSeconds":2,"failureThreshold":12}},{"op":"add","path":"/spec/template/spec/containers/0/readinessProbe","value":{"httpGet":{"path":"/ready","port":8080},"periodSeconds":5}}]'
kubectl rollout status deployment/slow-api -n ckadb-observe --timeout=180s
```

---

## 09 · Diagnose the pricing worker crash

<p>Deployment <code>pricing-worker</code> in namespace <code>ckadb-observe</code> is in CrashLoopBackOff. Its ConfigMap <code>pricing-config</code> is mounted at <code>/etc/pricing</code>, but the container command points at a file that does not exist there.</p>
<p>Inspect the events and the container's previous logs, then repair the container command of <code>pricing-worker</code> so it prints the contents of <code>/etc/pricing/config.yaml</code> and then sleeps for 3600 seconds. The Deployment must become Ready and the container must stop restarting.</p>

### Fix the container command

```bash
kubectl patch deployment pricing-worker -n ckadb-observe --type=json -p='[{"op":"replace","path":"/spec/template/spec/containers/0/command","value":["/bin/sh","-c","cat /etc/pricing/config.yaml && sleep 3600"]}]'
kubectl rollout status deployment/pricing-worker -n ckadb-observe --timeout=120s
```

---

## 10 · Replace the retired CronJob API

<p>The manifest at <code>/course/ckadb/10/cronjob.yaml</code> still declares <code>apiVersion: batch/v1beta1</code>, which this cluster no longer serves.</p>
<p>Rewrite the manifest to the supported API version, then apply it as CronJob <code>nightly-digest</code> in namespace <code>ckadb-observe</code>:</p>
<ul><li>schedule <code>0 3 * * *</code>,</li>
<li>container <code>digest</code>, image <code>busybox:1.36</code>, command <code>echo daily-digest</code>.</li></ul>

### Update the apiVersion and apply the CronJob

```bash
sed -i 's#apiVersion: batch/v1beta1#apiVersion: batch/v1#' /course/ckadb/10/cronjob.yaml
kubectl apply -f /course/ckadb/10/cronjob.yaml
```

---

## 11 · Load the notifier settings with envFrom

<p>The file <code>/course/ckadb/11/settings.env</code> contains the notifier configuration.</p>
<ol><li>Create ConfigMap <code>notifier-settings</code> in namespace <code>ckadb-config</code> from that file (keys <code>SMTP_HOST</code>, <code>SMTP_PORT</code>, <code>FROM_ADDRESS</code>).</li>
<li>Patch Deployment <code>notifier</code> so container <code>app</code> loads <strong>all</strong> keys from ConfigMap <code>notifier-settings</code> and from the existing Secret <code>notifier-credentials</code> through <code>envFrom</code>.</li>
<li>The Deployment must stay Ready.</li></ol>

### Create the ConfigMap and patch envFrom

```bash
kubectl create configmap notifier-settings -n ckadb-config --from-env-file=/course/ckadb/11/settings.env --dry-run=client -o yaml | kubectl apply -f -
kubectl patch deployment notifier -n ckadb-config --type=json -p='[{"op":"add","path":"/spec/template/spec/containers/0/envFrom","value":[{"configMapRef":{"name":"notifier-settings"}},{"secretRef":{"name":"notifier-credentials"}}]}]'
kubectl rollout status deployment/notifier -n ckadb-config --timeout=120s
```

---

## 12 · Apply team defaults with a LimitRange

<p>In namespace <code>ckadb-config</code>, create LimitRange <code>team-defaults</code> with type <code>Container</code> so that a container without resources:</p>
<ul><li>requests <code>100m</code> CPU and <code>64Mi</code> memory by default, and</li>
<li>is limited to <code>300m</code> CPU and <code>128Mi</code> memory by default.</li></ul>
<p>Then create Deployment <code>tiny-api</code> in that namespace with 2 replicas, container <code>api</code>, image <code>busybox:1.36</code>, command <code>sleep 3600</code> — and <strong>no</strong> <code>resources</code> block. The created Pods must show the default requests/limits from the LimitRange and be Ready.</p>

### Create the LimitRange and the Deployment

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: LimitRange
metadata:
  name: team-defaults
  namespace: ckadb-config
spec:
  limits:
  - type: Container
    default:
      cpu: 300m
      memory: 128Mi
    defaultRequest:
      cpu: 100m
      memory: 64Mi
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: tiny-api
  namespace: ckadb-config
spec:
  replicas: 2
  selector:
    matchLabels: {app: tiny-api}
  template:
    metadata:
      labels: {app: tiny-api}
    spec:
      containers:
      - name: api
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
EOF
kubectl rollout status deployment/tiny-api -n ckadb-config --timeout=120s
```

---

## 13 · Let a ServiceAccount read Pods

<p>Create ServiceAccount <code>pod-reader</code> in namespace <code>ckadb-security</code>. Grant it read-only access to Pods in that namespace through Role <code>pod-reader-role</code> (verbs <code>get</code>, <code>list</code>, <code>watch</code>) and RoleBinding <code>pod-reader-binding</code>. No other permissions are requested.</p>
<p>Verify with <code>kubectl auth can-i list pods -n ckadb-security --as=system:serviceaccount:ckadb-security:pod-reader</code>.</p>

### Create the ServiceAccount, Role and RoleBinding

```bash
kubectl create serviceaccount pod-reader -n ckadb-security
cat <<'EOF' | kubectl apply -f -
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: pod-reader-role
  namespace: ckadb-security
rules:
- apiGroups: [""]
  resources: ["pods"]
  verbs: ["get", "list", "watch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: pod-reader-binding
  namespace: ckadb-security
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: Role
  name: pod-reader-role
subjects:
- kind: ServiceAccount
  name: pod-reader
  namespace: ckadb-security
EOF
kubectl auth can-i list pods -n ckadb-security --as=system:serviceaccount:ckadb-security:pod-reader
```

---

## 14 · Give the token client its Secret

<p>Create Secret <code>api-token</code> in namespace <code>ckadb-security</code> from <code>/course/ckadb/14/token.txt</code> with key <code>token</code> (use the trimmed file value).</p>
<p>Patch Deployment <code>token-client</code> so container <code>app</code> has:</p>
<ul><li>environment variable <code>API_TOKEN</code> from that Secret key, and</li>
<li>the Secret mounted read-only at <code>/etc/apitoken</code> with file mode <code>0400</code>.</li></ul>
<p>The Deployment must stay Ready.</p>

### Create the Secret and patch the Deployment

```bash
kubectl create secret generic api-token -n ckadb-security --from-file=token=/course/ckadb/14/token.txt --dry-run=client -o yaml | kubectl apply -f -
kubectl patch deployment token-client -n ckadb-security --type=json -p='[{"op":"add","path":"/spec/template/spec/containers/0/env","value":[{"name":"API_TOKEN","valueFrom":{"secretKeyRef":{"name":"api-token","key":"token"}}}]},{"op":"add","path":"/spec/template/spec/volumes","value":[{"name":"apitoken","secret":{"secretName":"api-token","defaultMode":256}}]},{"op":"add","path":"/spec/template/spec/containers/0/volumeMounts","value":[{"name":"apitoken","mountPath":"/etc/apitoken","readOnly":true}]}]'
kubectl rollout status deployment/token-client -n ckadb-security --timeout=120s
```

---

## 15 · Repair the report Service

<p>Deployment <code>report</code> (container <code>web</code>, port 80) and Deployment <code>client</code> exist in namespace <code>ckadb-net</code>. Service <code>report</code> has no Endpoints, so requests from <code>client</code> to <code>report.ckadb-net.svc.cluster.local</code> fail.</p>
<p>Fix Service <code>report</code> (its selector and/or targetPort) so requests succeed. Do not change the Deployment's port.</p>

### Fix the Service selector and targetPort

```bash
kubectl patch service report -n ckadb-net --type=merge -p '{"spec":{"selector":{"app":"report"},"ports":[{"name":"http","port":80,"targetPort":80}]}}'
kubectl get endpoints report -n ckadb-net
kubectl exec deployment/client -n ckadb-net -- wget -q -T 3 -O - http://report.ckadb-net.svc.cluster.local/ | head -3
```

---

## 16 · Lock down outbound traffic with an egress policy

<p>In namespace <code>ckadb-net</code>, create NetworkPolicy <code>strict-egress</code> selecting Pods labelled <code>app=strict-client</code> and applying to <strong>Egress</strong> only.</p>
<ul><li>Allow egress to the namespace labelled <code>kubernetes.io/metadata.name=kube-system</code> on UDP and TCP port <code>53</code> (DNS).</li>
<li>Allow egress to Pods labelled <code>app=report</code> on TCP port <code>80</code>.</li>
<li>All other egress must be denied.</li></ul>
<p>From the <code>strict-client</code> Pod, DNS lookups and HTTP to <code>report</code> must still work; HTTP to <code>decoy</code> must fail.</p>

### Create the egress NetworkPolicy

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: strict-egress
  namespace: ckadb-net
spec:
  podSelector:
    matchLabels: {app: strict-client}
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
        matchLabels: {app: report}
    ports:
    - protocol: TCP
      port: 80
EOF
kubectl exec deployment/strict-client -n ckadb-net -- nslookup report.ckadb-net.svc.cluster.local
```

---

## 17 · Split the portal with path-based Ingress

<p>Deployments and Services <code>shop</code> and <code>support</code> are running in namespace <code>ckadb-net</code> (each serves an index page on port 80).</p>
<p>Create Ingress <code>portal</code> in that namespace with IngressClass <code>nginx</code> and host <code>portal.labs.local</code>:</p>
<ul><li>path <code>/</code> (Prefix) → Service <code>shop</code> port <code>80</code>;</li>
<li>path <code>/support</code> (Prefix) → Service <code>support</code> port <code>80</code>.</li></ul>
<p>The support app serves its page only at <code>/</code>, so use the nginx annotation <code>nginx.ingress.kubernetes.io/rewrite-target: /</code> to rewrite the request path before it reaches the Service.</p>
<p>Through the ingress controller on NodePort <code>30080</code>, <code>/</code> must return the shop page and <code>/support</code> must return the support page.</p>

### Create the two-path Ingress

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: portal
  namespace: ckadb-net
  annotations:
    nginx.ingress.kubernetes.io/rewrite-target: /
spec:
  ingressClassName: nginx
  rules:
  - host: portal.labs.local
    http:
      paths:
      - path: /support
        pathType: Prefix
        backend:
          service:
            name: support
            port:
              number: 80
      - path: /
        pathType: Prefix
        backend:
          service:
            name: shop
            port:
              number: 80
EOF
curl -s -H 'Host: portal.labs.local' http://127.0.0.1:30080/ | head -2
```

---
