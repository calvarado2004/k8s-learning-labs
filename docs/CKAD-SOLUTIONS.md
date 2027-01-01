# CKAD A — worked solutions

Original solutions for the K8s Learning Labs exercises. Try the task first;
then compare one valid approach. Equivalent valid answers may exist.

## 01 · Ship the greeting image

<p>The small landing page in <code>/course/ckad/01</code> is built from a BusyBox image. The current Dockerfile exposes the wrong port and runs as root.</p>
<ul><li>Update the Dockerfile so BusyBox httpd serves <code>index.html</code> from <code>/var/www/index.html</code> on port <code>8080</code>, and the image runs as UID <code>10001</code>.</li>
<li>Build and push the image as <code>registry.labs.local:5000/ckad/greeter:v1</code>.</li>
<li>Create Deployment <code>greeter</code> in namespace <code>ckad-build</code> with container <code>web</code>, two replicas and that image. It must become Ready.</li></ul>
<p>The local registry is reachable as <code>registry.labs.local:5000</code>; use <code>sudo docker</code> if your shell asks for permission.</p>

### Fix the Dockerfile

Serve /var/www as UID 10001 on port 8080.

```bash
cat > /course/ckad/01/Dockerfile <<'EOF'
FROM busybox:1.36
COPY index.html /var/www/index.html
WORKDIR /var/www
USER 10001
EXPOSE 8080
CMD ["busybox", "httpd", "-f", "-p", "8080"]
EOF
cd /course/ckad/01 && sudo docker build -t registry.labs.local:5000/ckad/greeter:v1 . && sudo docker push registry.labs.local:5000/ckad/greeter:v1
```

### Create the Deployment

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: apps/v1
kind: Deployment
metadata:
  name: greeter
  namespace: ckad-build
spec:
  replicas: 2
  selector:
    matchLabels: {app: greeter}
  template:
    metadata:
      labels: {app: greeter}
    spec:
      containers:
      - name: web
        image: registry.labs.local:5000/ckad/greeter:v1
        ports:
        - containerPort: 8080
EOF
kubectl rollout status deployment/greeter -n ckad-build
```

---

## 02 · Fix the inventory CronJob

<p>An incomplete CronJob called <code>inventory-sync</code> already exists in namespace <code>ckad-jobs</code>. The team needs it to run every 15 minutes without overlapping runs.</p>
<p>Patch it so that it:</p>
<ul><li>uses schedule <code>*/15 * * * *</code>,</li>
<li>forbids concurrent runs,</li>
<li>keeps at most <code>2</code> successful Jobs and <code>1</code> failed Job, and</li>
<li>keeps container <code>counter</code>, image <code>busybox:1.36</code>, and its <code>echo inventory-check</code> command.</li></ul>

### Patch the CronJob

```bash
kubectl patch cronjob inventory-sync -n ckad-jobs --type=merge -p '{"spec":{"schedule":"*/15 * * * *","concurrencyPolicy":"Forbid","successfulJobsHistoryLimit":2,"failedJobsHistoryLimit":1}}'
```

---

## 03 · Add a checkout log sidecar

<p>Deployment <code>checkout</code> in namespace <code>ckad-patterns</code> has one container, <code>api</code>, which appends dates to <code>/var/log/checkout/access.log</code>.</p>
<p>Add a sidecar named <code>log-tail</code> to its Pod template. It must use <code>busybox:1.36</code> and follow that same file with <code>tail -F</code>. Both containers must mount a shared emptyDir volume named <code>checkout-logs</code> at <code>/var/log/checkout</code>. The Deployment must roll out successfully.</p>

### Patch the Deployment

```bash
kubectl patch deployment checkout -n ckad-patterns --type=json -p='[{"op":"add","path":"/spec/template/spec/volumes","value":[{"name":"checkout-logs","emptyDir":{}}]},{"op":"add","path":"/spec/template/spec/containers/0/volumeMounts","value":[{"name":"checkout-logs","mountPath":"/var/log/checkout"}]},{"op":"add","path":"/spec/template/spec/containers/-","value":{"name":"log-tail","image":"busybox:1.36","command":["/bin/sh","-c","tail -F /var/log/checkout/access.log"],"volumeMounts":[{"name":"checkout-logs","mountPath":"/var/log/checkout"}]}}]'
kubectl rollout status deployment/checkout -n ckad-patterns
```

---

## 04 · Generate a report with an initContainer

<p>Create Pod <code>report-builder</code> in namespace <code>ckad-patterns</code>.</p>
<ul><li>Init container <code>seed</code> uses <code>busybox:1.36</code> and writes exactly <code>ready-to-build</code> (no trailing label) to <code>/work/report.txt</code>.</li>
<li>Main container <code>report</code> uses <code>busybox:1.36</code>, prints the file and then sleeps for 3600 seconds.</li>
<li>Both containers share emptyDir volume <code>work</code>, mounted at <code>/work</code>.</li></ul>

### Create the Pod

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata:
  name: report-builder
  namespace: ckad-patterns
spec:
  volumes:
  - name: work
    emptyDir: {}
  initContainers:
  - name: seed
    image: busybox:1.36
    command: ["/bin/sh", "-c", "echo -n ready-to-build > /work/report.txt"]
    volumeMounts:
    - {name: work, mountPath: /work}
  containers:
  - name: report
    image: busybox:1.36
    command: ["/bin/sh", "-c", "cat /work/report.txt; sleep 3600"]
    volumeMounts:
    - {name: work, mountPath: /work}
EOF
kubectl wait --for=condition=Ready pod/report-builder -n ckad-patterns --timeout=90s
```

---

## 05 · Bind a claim to a static volume

<p>PersistentVolume <code>media-store</code> already exists in the cluster. Create in namespace <code>ckad-storage</code>:</p>
<ul><li>PVC <code>media-claim</code> requesting <code>500Mi</code> with access mode <code>ReadWriteOnce</code> and no StorageClass (<code>storageClassName: ""</code>).</li>
<li>Pod <code>album-reader</code> using <code>busybox:1.36</code>, running <code>sleep 3600</code>, with the claim mounted at <code>/mnt/media</code>.</li></ul>
<p>The PVC must become Bound and the Pod must run.</p>

### Create the PVC and Pod

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: media-claim
  namespace: ckad-storage
spec:
  accessModes: [ReadWriteOnce]
  storageClassName: ""
  resources:
    requests:
      storage: 500Mi
---
apiVersion: v1
kind: Pod
metadata:
  name: album-reader
  namespace: ckad-storage
spec:
  containers:
  - name: reader
    image: busybox:1.36
    command: ["sh", "-c", "sleep 3600"]
    volumeMounts:
    - name: media
      mountPath: /mnt/media
  volumes:
  - name: media
    persistentVolumeClaim:
      claimName: media-claim
EOF
kubectl wait --for=jsonpath='{.status.phase}'=Bound pvc/media-claim -n ckad-storage --timeout=60s
kubectl wait --for=condition=Ready pod/album-reader -n ckad-storage --timeout=120s
```

---

## 06 · Roll the catalog forward safely

<p>Deployment <code>catalog</code> in namespace <code>ckad-deploy</code> runs three replicas of <code>nginx:1.25</code>.</p>
<p>Update it to <code>nginx:1.27</code> with a rolling update that allows one extra Pod and zero unavailable Pods. Keep three replicas and wait for the rollout to succeed.</p>

### Set the image and strategy

```bash
kubectl patch deployment catalog -n ckad-deploy --type=merge -p '{"spec":{"strategy":{"type":"RollingUpdate","rollingUpdate":{"maxSurge":1,"maxUnavailable":0}}}}'
kubectl set image deployment/catalog web=nginx:1.27 -n ckad-deploy
kubectl rollout status deployment/catalog -n ckad-deploy --timeout=120s
```

---

## 07 · Cut over to the green release

<p>Namespace <code>ckad-deploy</code> has a blue release: Deployment <code>checkout-blue</code> (2 replicas) and Service <code>checkout-svc</code>. The service currently selects <code>track=blue</code>.</p>
<p>Create Deployment <code>checkout-green</code> with 2 replicas using <code>nginx:1.27</code> and Pod labels <code>app=checkout</code>, <code>track=green</code>. Then change <code>checkout-svc</code> to select only the green Pods. Leave the blue Deployment running.</p>

### Create green and cut over the Service

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: apps/v1
kind: Deployment
metadata:
  name: checkout-green
  namespace: ckad-deploy
spec:
  replicas: 2
  selector:
    matchLabels:
      app: checkout
      track: green
  template:
    metadata:
      labels:
        app: checkout
        track: green
    spec:
      containers:
      - name: web
        image: nginx:1.27
EOF
kubectl patch service checkout-svc -n ckad-deploy --type=merge -p '{"spec":{"selector":{"app":"checkout","track":"green"}}}'
kubectl rollout status deployment/checkout-green -n ckad-deploy --timeout=120s
```

---

## 08 · Install the ledger Helm chart

<p>Install the supplied chart at <code>/course/ckad/08/ledger</code> as Helm release <code>ledger</code> in namespace <code>ckad-helm</code>.</p>
<ul><li>Use two replicas and image tag <code>1.27-alpine</code>.</li>
<li>The chart's Deployment is named <code>ledger</code>; it must become Ready.</li>
<li>Keep the release installed in the <code>ckad-helm</code> namespace. No extra repositories are needed.</li></ul>

### Install from the local chart

```bash
helm upgrade --install ledger /course/ckad/08/ledger -n ckad-helm --create-namespace --set replicaCount=2 --set image.tag=1.27-alpine --wait --timeout 2m
```

---

## 09 · Repair and apply a Kustomize overlay

<p>The base manifest under <code>/course/ckad/09/base</code> still uses a removed Deployment API version, and <code>selector</code> is missing. Repair the base for <code>apps/v1</code> so its selector matches <code>app: pulse-api</code>.</p>
<p>Then apply the overlay in <code>/course/ckad/09/overlay</code>. It sets namespace <code>ckad-kustomize</code>, two replicas, image tag <code>1.27</code>, and the label <code>env=prod</code>. The resulting Deployment is <code>pulse-api</code>.</p>

### Update the base manifest

```bash
python3 - <<'EOF'
from pathlib import Path
p=Path('/course/ckad/09/base/deployment.yaml')
s=p.read_text()
s=s.replace('apiVersion: apps/v1beta1','apiVersion: apps/v1')
s=s.replace('  replicas: 1\n','  replicas: 1\n  selector:\n    matchLabels:\n      app: pulse-api\n')
p.write_text(s)
EOF
kubectl apply -k /course/ckad/09/overlay
kubectl rollout status deployment/pulse-api -n ckad-kustomize
```

---

## 10 · Give edge-gateway health probes

<p>Deployment <code>edge-gateway</code> in <code>ckad-observe</code> serves three endpoints through its NGINX config: <code>/healthz</code>, <code>/ready</code> and <code>/live</code> on port 80.</p>
<p>Add all three probes to container <code>edge</code> using HTTP GET on port 80: a startup probe for <code>/healthz</code>, a readiness probe for <code>/ready</code>, and a liveness probe for <code>/live</code>. The Deployment must become Ready.</p>

### Patch the probes

```bash
kubectl patch deployment edge-gateway -n ckad-observe --type=json -p='[{"op":"add","path":"/spec/template/spec/containers/0/startupProbe","value":{"httpGet":{"path":"/healthz","port":80},"periodSeconds":2,"failureThreshold":20}},{"op":"add","path":"/spec/template/spec/containers/0/readinessProbe","value":{"httpGet":{"path":"/ready","port":80},"periodSeconds":5}},{"op":"add","path":"/spec/template/spec/containers/0/livenessProbe","value":{"httpGet":{"path":"/live","port":80},"periodSeconds":10}}]'
kubectl rollout status deployment/edge-gateway -n ckad-observe
```

---

## 11 · Find the retry code in the logs

<p>Pod <code>batch-reader</code> in namespace <code>ckad-observe</code> is running and has emitted several log lines. Inspect its logs, find the warning's retry code, and write only that code (no spaces) to <code>/course/ckad/11/code.txt</code>.</p>

### Read the log and save the code

```bash
kubectl logs batch-reader -n ckad-observe | grep WARN
kubectl logs batch-reader -n ckad-observe | sed -n 's/.*code=\([^ ]*\).*/\1/p' | tr -d '\n' > /course/ckad/11/code.txt
```

---

## 12 · Configure Storefront from ConfigMap and Secret

<p>Deployment <code>storefront-api</code> in namespace <code>ckad-config</code> reads two values from its environment. ConfigMap <code>storefront-settings</code> exists; the discount code is in <code>/course/ckad/12/discount.txt</code>.</p>
<ol><li>Create Secret <code>storefront-secret</code> with key <code>DISCOUNT_CODE</code> containing the trimmed file value.</li>
<li>Patch the Deployment so container <code>api</code> gets <code>CURRENCY</code> from the ConfigMap key of that name and <code>DISCOUNT_CODE</code> from the Secret key of that name.</li>
<li>Mount the whole ConfigMap at <code>/etc/storefront-settings</code> (read-only).</li></ol>
<p>Keep the Deployment available.</p>

### Create the Secret and patch the Deployment

```bash
kubectl create secret generic storefront-secret -n ckad-config --from-file=DISCOUNT_CODE=/course/ckad/12/discount.txt --dry-run=client -o yaml | kubectl apply -f -
kubectl patch deployment storefront-api -n ckad-config --type=json -p='[{"op":"add","path":"/spec/template/spec/volumes","value":[{"name":"storefront-settings","configMap":{"name":"storefront-settings"}}]},{"op":"add","path":"/spec/template/spec/containers/0/env","value":[{"name":"CURRENCY","valueFrom":{"configMapKeyRef":{"name":"storefront-settings","key":"CURRENCY"}}},{"name":"DISCOUNT_CODE","valueFrom":{"secretKeyRef":{"name":"storefront-secret","key":"DISCOUNT_CODE"}}}]},{"op":"add","path":"/spec/template/spec/containers/0/volumeMounts","value":[{"name":"storefront-settings","mountPath":"/etc/storefront-settings","readOnly":true}]}]'
kubectl rollout status deployment/storefront-api -n ckad-config
```

---

## 13 · Harden the billing Pod identity

<p>Deployment <code>billing-api</code> in <code>ckad-security</code> must run with a reduced identity.</p>
<ul><li>Create ServiceAccount <code>billing-sa</code>.</li>
<li>Make the Pod use it and disable automatic service-account token mounting.</li>
<li>Pod-level security: <code>runAsNonRoot: true</code>, <code>runAsUser: 20001</code>.</li>
<li>Container <code>api</code>: <code>readOnlyRootFilesystem: true</code>, <code>allowPrivilegeEscalation: false</code>, drop all capabilities and use the <code>RuntimeDefault</code> seccomp profile.</li></ul>
<p>Keep the container running and the Deployment Ready.</p>

### Create the ServiceAccount and apply the security context

```bash
kubectl create serviceaccount billing-sa -n ckad-security
kubectl patch deployment billing-api -n ckad-security --type=merge -p '{"spec":{"template":{"spec":{"serviceAccountName":"billing-sa","automountServiceAccountToken":false,"securityContext":{"runAsNonRoot":true,"runAsUser":20001},"containers":[{"name":"api","image":"busybox:1.36","command":["/bin/sh","-c","sleep 3600"],"securityContext":{"readOnlyRootFilesystem":true,"allowPrivilegeEscalation":false,"capabilities":{"drop":["ALL"]},"seccompProfile":{"type":"RuntimeDefault"}}}]}}}}'
kubectl rollout status deployment/billing-api -n ckad-security
```

---

## 14 · Budget a reporting Deployment

<p>In namespace <code>ckad-scale</code>, create ResourceQuota <code>team-budget</code> with hard limits <code>pods=6</code>, <code>requests.cpu=1</code>, <code>requests.memory=512Mi</code>, <code>limits.cpu=3</code> and <code>limits.memory=1Gi</code>.</p>
<p>Create Deployment <code>report-api</code> with 2 replicas and container <code>api</code> using <code>busybox:1.36</code> (run <code>sleep 3600</code>). Each Pod must request <code>100m</code> CPU and <code>64Mi</code> memory, and be limited to <code>300m</code> CPU and <code>128Mi</code> memory. It must become Ready under the quota.</p>

### Create quota and Deployment

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: ResourceQuota
metadata: {name: team-budget, namespace: ckad-scale}
spec:
  hard:
    pods: "6"
    requests.cpu: "1"
    requests.memory: 512Mi
    limits.cpu: "3"
    limits.memory: 1Gi
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: report-api, namespace: ckad-scale}
spec:
  replicas: 2
  selector: {matchLabels: {app: report-api}}
  template:
    metadata: {labels: {app: report-api}}
    spec:
      containers:
      - name: api
        image: busybox:1.36
        command: ["/bin/sh", "-c", "sleep 3600"]
        resources:
          requests: {cpu: 100m, memory: 64Mi}
          limits: {cpu: 300m, memory: 128Mi}
EOF
kubectl rollout status deployment/report-api -n ckad-scale
```

---

## 15 · Use a custom resource

<p>The file <code>/course/ckad/15/widget-crd.yaml</code> defines the <code>Widget</code> resource in group <code>learning.labs</code>.</p>
<p>Install the CRD, wait for it to be Established, then create custom resource <code>signup-widget</code> in namespace <code>ckad-extend</code> with <code>spec.size: 3</code> and <code>spec.colour: gold</code>.</p>

### Install the CRD and create the Widget

```bash
kubectl apply -f /course/ckad/15/widget-crd.yaml
kubectl wait --for=condition=Established crd/widgets.learning.labs --timeout=60s
cat <<'EOF' | kubectl apply -f -
apiVersion: learning.labs/v1
kind: Widget
metadata:
  name: signup-widget
  namespace: ckad-extend
spec:
  size: 3
  colour: gold
EOF
```

---

## 16 · Publish the cafe through Ingress

<p>Deployment <code>cafe</code> and Service <code>cafe</code> (port 80) are running in namespace <code>ckad-net</code>.</p>
<p>Create Ingress <code>cafe</code> in that namespace for host <code>cafe.labs.local</code>, path <code>/</code> with path type <code>Prefix</code>, sending traffic to Service <code>cafe</code> on port <code>80</code>. Use the cluster's <code>nginx</code> IngressClass. The host should return the cafe page through the ingress controller on NodePort <code>30080</code>.</p>

### Create the Ingress

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: cafe
  namespace: ckad-net
spec:
  ingressClassName: nginx
  rules:
  - host: cafe.labs.local
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: cafe
            port:
              number: 80
EOF
```

---

## 17 · Restrict traffic to the backend

<p>Namespace <code>ckad-net</code> contains pods <code>frontend</code> (label <code>app=frontend</code>), <code>backend</code> (<code>app=backend</code>) and <code>outsider</code> (<code>app=outsider</code>). Service <code>backend</code> exposes the backend on TCP port 80.</p>
<p>Create NetworkPolicy <code>backend-allow-frontend</code> that selects the backend Pods and allows Ingress only from Pods labelled <code>app=frontend</code> on TCP port 80. Traffic from <code>outsider</code> must be blocked.</p>

### Apply the NetworkPolicy

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: backend-allow-frontend
  namespace: ckad-net
spec:
  podSelector:
    matchLabels:
      app: backend
  policyTypes: [Ingress]
  ingress:
  - from:
    - podSelector:
        matchLabels:
          app: frontend
    ports:
    - protocol: TCP
      port: 80
EOF
```

---
