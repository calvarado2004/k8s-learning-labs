# CKA B — worked solutions

Original solutions for the K8s Learning Labs exercises. Try the task first;
then compare one valid approach. Equivalent valid answers may exist.

## 01 · Pin a node-local archive volume to one worker

<p>Create a node-local PersistentVolume <code>job-archive</code>:</p>
<ul><li>capacity <code>2Gi</code>, access mode <code>ReadWriteOnce</code>, reclaim policy <code>Retain</code>, storage class <code>archive</code>;</li>
<li><code>local.path: /srv/ckab-archive</code>, with node affinity allowing only <code>labs-worker-1</code> (label <code>kubernetes.io/hostname</code>).</li></ul>
<p>Then create PVC <code>job-archive-claim</code> in namespace <code>ckab-storage</code> (1Gi, ReadWriteOnce, class <code>archive</code>) and Pod <code>archive-writer</code> (busybox:1.36, command <code>sleep 3600</code>) mounting it at <code>/archive</code>. The claim must bind and the Pod must run on <code>labs-worker-1</code>. StorageClass <code>archive</code> exists and uses <code>WaitForFirstConsumer</code>.</p>

### Create the PV, claim and Pod

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: PersistentVolume
metadata:
  name: job-archive
spec:
  capacity: {storage: 2Gi}
  accessModes: [ReadWriteOnce]
  persistentVolumeReclaimPolicy: Retain
  storageClassName: archive
  local: {path: /srv/ckab-archive}
  nodeAffinity:
    required:
      nodeSelectorTerms:
      - matchExpressions:
        - key: kubernetes.io/hostname
          operator: In
          values: [labs-worker-1]
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {name: job-archive-claim, namespace: ckab-storage}
spec:
  accessModes: [ReadWriteOnce]
  storageClassName: archive
  resources: {requests: {storage: 1Gi}}
---
apiVersion: v1
kind: Pod
metadata: {name: archive-writer, namespace: ckab-storage}
spec:
  containers:
  - name: writer
    image: busybox:1.36
    command: ["sh", "-c", "sleep 3600"]
    volumeMounts: [{name: archive, mountPath: /archive}]
  volumes:
  - name: archive
    persistentVolumeClaim: {claimName: job-archive-claim}
EOF
kubectl wait --for=jsonpath='{.status.phase}'=Bound pvc/job-archive-claim -n ckab-storage --timeout=60s
kubectl wait --for=condition=Ready pod/archive-writer -n ckab-storage --timeout=120s
```

---

## 02 · Repair the legacy claim that cannot bind

<p>PVC <code>legacy-claim</code> in namespace <code>ckab-storage</code> is Pending: it asks for storage class <code>standard</code>, which does not exist. PersistentVolume <code>legacy-store</code> (class <code>legacy</code>, 1Gi, ReadWriteOnce) is available and Deployment <code>legacy-app</code> already uses the claim at <code>/mnt/legacy</code>.</p>
<p>Make <code>legacy-claim</code> bind to <code>legacy-store</code> and get <code>legacy-app</code> Ready. Keep the claim's name and namespace.</p>

### Recreate the claim with the right storage class

```bash
kubectl delete pvc legacy-claim -n ckab-storage
cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {name: legacy-claim, namespace: ckab-storage}
spec:
  accessModes: [ReadWriteOnce]
  storageClassName: legacy
  volumeName: legacy-store
  resources: {requests: {storage: 1Gi}}
EOF
kubectl rollout status deployment/legacy-app -n ckab-storage --timeout=120s
```

---

## 03 · Bind a dashboard reader to the view ClusterRole

<p>ServiceAccount <code>dashboard-reader</code> exists in namespace <code>ckab-arch</code>. Bind it to the built-in ClusterRole <code>view</code> in that namespace only, using RoleBinding <code>dashboard-reader-view</code>.</p>
<p>Verify it can list Pods in <code>ckab-arch</code> but cannot list Pods in <code>kube-system</code>.</p>

### Create the namespace-scoped RoleBinding

```bash
kubectl create rolebinding dashboard-reader-view -n ckab-arch --clusterrole=view --serviceaccount=ckab-arch:dashboard-reader
kubectl auth can-i list pods -n ckab-arch --as=system:serviceaccount:ckab-arch:dashboard-reader
kubectl auth can-i list pods -n kube-system --as=system:serviceaccount:ckab-arch:dashboard-reader || true
```

---

## 04 · Issue a certificate and kubeconfig for metrics-auditor

<p>Create a kubeconfig for user <code>metrics-auditor</code> (group <code>platform</code>) signed by this cluster's certificate authority:</p>
<ol><li>Generate a private key and CSR, submit CertificateSigningRequest <code>metrics-auditor-csr</code> with signerName <code>kubernetes.io/kube-apiserver-client</code> and usages <code>client auth</code>, then approve it.</li>
<li>Write a kubeconfig to <code>/course/ckab/04/metrics-auditor.kubeconfig</code> using the issued certificate.</li>
<li>In namespace <code>ckab-arch</code>, grant the user read access to Pods via the built-in <code>view</code> ClusterRole (RoleBinding <code>metrics-auditor-view</code>).</li></ol>
<p>With that kubeconfig, <code>metrics-auditor</code> must be able to list Pods in <code>ckab-arch</code> and must not be able to list Secrets there.</p>

### Submit and approve the CSR

```bash
mkdir -p /course/ckab/04 && cd /course/ckab/04
kubectl delete csr metrics-auditor-csr --ignore-not-found
openssl req -new -newkey rsa:2048 -nodes -keyout metrics-auditor.key -out metrics-auditor.csr -subj "/CN=metrics-auditor/O=platform"
REQ=$(base64 -w0 metrics-auditor.csr)
cat > csr.yaml <<EOF
apiVersion: certificates.k8s.io/v1
kind: CertificateSigningRequest
metadata:
  name: metrics-auditor-csr
spec:
  request: $REQ
  signerName: kubernetes.io/kube-apiserver-client
  usages: ["client auth"]
EOF
kubectl apply -f csr.yaml
kubectl certificate approve metrics-auditor-csr
for i in $(seq 1 30); do [ -n "$(kubectl get csr metrics-auditor-csr -o jsonpath='{.status.certificate}')" ] && break; sleep 1; done
kubectl get csr metrics-auditor-csr -o jsonpath='{.status.certificate}' | base64 -d > metrics-auditor.crt
kubectl create rolebinding metrics-auditor-view -n ckab-arch --clusterrole=view --user=metrics-auditor
```

### Build the kubeconfig

```bash
cd /course/ckab/04
SERVER=$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')
CA=$(kubectl config view --raw --minify -o jsonpath='{.clusters[0].cluster.certificate-authority-data}')
echo $CA | base64 -d > metrics-auditor-ca.crt
kubectl config --kubeconfig=metrics-auditor.kubeconfig set-cluster kubernetes --server=$SERVER --certificate-authority=metrics-auditor-ca.crt --embed-certs=true
kubectl config --kubeconfig=metrics-auditor.kubeconfig set-credentials metrics-auditor --client-certificate=metrics-auditor.crt --client-key=metrics-auditor.key --embed-certs=true
kubectl config --kubeconfig=metrics-auditor.kubeconfig set-context metrics-auditor --cluster=kubernetes --user=metrics-auditor
kubectl config --kubeconfig=metrics-auditor.kubeconfig use-context metrics-auditor
kubectl --kubeconfig=metrics-auditor.kubeconfig get pods -n ckab-arch
```

---

## 05 · Mint a kubeadm join token and record the command

<p>Create a kubeadm bootstrap token for a new worker and record the complete join command in <code>/course/ckab/05/join-command.txt</code>.</p>
<ul><li>The token TTL must be about 30 minutes.</li>
<li>The recorded command must be able to join a worker to this cluster and include the discovery CA hash.</li></ul>

### Create the token and save the command

```bash
mkdir -p /course/ckab/05
kubeadm token create --print-join-command --ttl 30m > /course/ckab/05/join-command.txt
cat /course/ckab/05/join-command.txt
```

---

## 06 · Turn on kubelet client certificate rotation

<p>The control-plane node's kubelet is not configured to rotate its client certificates.</p>
<p>Inspect <code>/var/lib/kubelet/config.yaml</code>, set <code>rotateCertificates: true</code>, and restart the kubelet so the setting takes effect. Keep the node Ready.</p>

### Enable rotation and restart kubelet

```bash
sudo sed -i 's/rotateCertificates: false/rotateCertificates: true/' /var/lib/kubelet/config.yaml
sudo systemctl restart kubelet
kubectl get node labs-control
```

---

## 07 · Install the clock chart with Helm overrides

<p>The chart at <code>/course/ckab/07/clock</code> renders Deployment <code>clock</code> and Service <code>clock</code>.</p>
<ul><li>Install it as release <code>clock</code> in namespace <code>ckab-helm</code> with <code>replicaCount=2</code> and image tag <code>1.31-alpine</code>.</li>
<li>All replicas must be Ready.</li></ul>

### Install the release

```bash
helm upgrade --install clock /course/ckab/07/clock -n ckab-helm --create-namespace --set replicaCount=2 --set image.tag=1.31-alpine --wait --timeout 2m
kubectl rollout status deployment/clock -n ckab-helm --timeout=120s
```

---

## 08 · Repair the ledger Deployment's ConfigMap key

<p>Deployment <code>ledger-api</code> in namespace <code>ckab-trouble</code> never becomes Ready: its container refers to a ConfigMap key that does not exist. ConfigMap <code>ledger-config</code> exists.</p>
<p>Inspect the Pod events, then repair the Deployment so the environment variable <code>DSN</code> reads the ConfigMap's <code>LEDGER_DSN</code> key. The Deployment must become Ready.</p>

### Fix the configMapKeyRef

```bash
kubectl patch deployment ledger-api -n ckab-trouble --type=json -p='[{"op":"replace","path":"/spec/template/spec/containers/0/env/0/valueFrom/configMapKeyRef/key","value":"LEDGER_DSN"}]'
kubectl rollout status deployment/ledger-api -n ckab-trouble --timeout=120s
```

---

## 09 · Repair the inventory Service selector

<p>Deployment <code>inventory</code> runs in namespace <code>ckab-trouble</code>, and Service <code>inventory</code> exists, but the Service has no Endpoints. Requests from the <code>client</code> Deployment to <code>inventory.ckab-trouble.svc.cluster.local</code> fail.</p>
<p>Find the mismatch and fix Service <code>inventory</code> so the client can reach it.</p>

### Fix the Service selector

```bash
kubectl patch service inventory -n ckab-trouble --type=merge -p '{"spec":{"selector":{"app":"inventory"}}}'
kubectl get endpoints inventory -n ckab-trouble
kubectl exec deployment/client -n ckab-trouble -- wget -q -T 3 -O - http://inventory.ckab-trouble.svc.cluster.local/ | head -3
```

---

## 10 · Right-size the report-jobs request to get it scheduled

<p>Deployment <code>report-jobs</code> in namespace <code>ckab-trouble</code> stays Pending.</p>
<p>Find the scheduler's reason and fix the Deployment so it schedules and becomes Ready. Keep container <code>worker</code>'s CPU request at or below <code>500m</code>.</p>

### Lower the CPU request

```bash
kubectl patch deployment report-jobs -n ckab-trouble --type=json -p='[{"op":"replace","path":"/spec/template/spec/containers/0/resources/requests/cpu","value":"250m"}]'
kubectl rollout status deployment/report-jobs -n ckab-trouble --timeout=120s
```

---

## 11 · Create the docs-site ConfigMap the Deployment needs

<p>Deployment <code>docs-site</code> in namespace <code>ckab-trouble</code> is stuck in ContainerCreating because ConfigMap <code>docs-site-config</code> does not exist. Its Pod template mounts that ConfigMap at <code>/usr/share/nginx/html</code> and expects the key <code>index.html</code>.</p>
<p>The file <code>/course/ckab/11/index.html</code> holds the page. Create the ConfigMap with key <code>index.html</code> containing that file and wait for the Deployment.</p>

### Create the missing ConfigMap

```bash
kubectl create configmap docs-site-config -n ckab-trouble --from-file=index.html=/course/ckab/11/index.html --dry-run=client -o yaml | kubectl apply -f -
kubectl rollout status deployment/docs-site -n ckab-trouble --timeout=120s
```

---

## 12 · Spread two replicas with pod anti-affinity

<p>Create Deployment <code>spread-api</code> in namespace <code>ckab-sched</code>:</p>
<ul><li><code>2</code> replicas, container <code>app</code> using <code>busybox:1.36</code> with command <code>sleep 3600</code>, labels <code>app: spread-api</code>;</li>
<li>a required pod anti-affinity with topology key <code>kubernetes.io/hostname</code> and label selector <code>app: spread-api</code>, so the replicas land on different nodes.</li></ul>
<p>Both Pods must be Ready on different nodes.</p>

### Create the anti-affine Deployment

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: apps/v1
kind: Deployment
metadata: {name: spread-api, namespace: ckab-sched}
spec:
  replicas: 2
  selector: {matchLabels: {app: spread-api}}
  template:
    metadata: {labels: {app: spread-api}}
    spec:
      affinity:
        podAntiAffinity:
          requiredDuringSchedulingIgnoredDuringExecution:
          - labelSelector:
              matchLabels: {app: spread-api}
            topologyKey: kubernetes.io/hostname
      containers:
      - name: app
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
EOF
kubectl rollout status deployment/spread-api -n ckab-sched --timeout=120s
```

---

## 13 · Taint worker-2 and tolerate it for the ingest Deployment

<p>Add the taint <code>dedicated=ingest:NoSchedule</code> to node <code>labs-worker-2</code>.</p>
<p>Then update Deployment <code>ingest</code> in namespace <code>ckab-sched</code> so its Pods tolerate that taint and are scheduled on <code>labs-worker-2</code>. The Deployment must become Ready.</p>

### Add the taint and toleration

```bash
kubectl taint nodes labs-worker-2 dedicated=ingest:NoSchedule --overwrite
kubectl patch deployment ingest -n ckab-sched --type=json -p='[{"op":"add","path":"/spec/template/spec/tolerations","value":[{"key":"dedicated","operator":"Equal","value":"ingest","effect":"NoSchedule"}]},{"op":"add","path":"/spec/template/spec/nodeSelector","value":{"kubernetes.io/hostname":"labs-worker-2"}}]'
kubectl rollout status deployment/ingest -n ckab-sched --timeout=120s
```

---

## 14 · Give the critical batch a PriorityClass

<p>Create PriorityClass <code>critical-batch</code> with value <code>100000</code>, <code>preemptionPolicy: Never</code> and <code>globalDefault: false</code>.</p>
<p>Create Deployment <code>batch-critical</code> in namespace <code>ckab-sched</code>: one replica, container <code>worker</code>, image <code>busybox:1.36</code>, command <code>sleep 3600</code>, <code>priorityClassName: critical-batch</code>. It must become Ready.</p>

### Create the PriorityClass and Deployment

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: scheduling.k8s.io/v1
kind: PriorityClass
metadata: {name: critical-batch}
value: 100000
preemptionPolicy: Never
globalDefault: false
description: "CKAD CKA B critical batch work"
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: batch-critical, namespace: ckab-sched}
spec:
  replicas: 1
  selector: {matchLabels: {app: batch-critical}}
  template:
    metadata: {labels: {app: batch-critical}}
    spec:
      priorityClassName: critical-batch
      containers:
      - name: worker
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
EOF
kubectl rollout status deployment/batch-critical -n ckab-sched --timeout=120s
```

---

## 15 · Add a custom hosts entry to CoreDNS

<p>Add a host entry to the cluster CoreDNS so Pods resolve <code>legacy.internal</code> to <code>10.20.30.40</code>.</p>
<p>Use the existing <code>hosts</code> block in the <code>coredns</code> ConfigMap in namespace <code>kube-system</code>. Do not break existing cluster DNS (for example <code>registry.labs.local</code> must still resolve). Verify with a Pod lookup.</p>

### Patch the Corefile hosts block

```bash
kubectl -n kube-system get configmap coredns -o json > /tmp/coredns.json
python3 - <<'PY'
import json
p='/tmp/coredns.json'; d=json.load(open(p)); c=d['data']['Corefile']
if 'legacy.internal' not in c:
    c=c.replace('hosts {', 'hosts {\n            10.20.30.40 legacy.internal', 1)
d['data']['Corefile']=c
json.dump(d, open(p,'w'))
PY
kubectl apply -f /tmp/coredns.json
kubectl -n kube-system rollout restart deployment/coredns
kubectl -n kube-system rollout status deployment/coredns --timeout=120s
kubectl exec deployment/client -n ckab-trouble -- nslookup legacy.internal || true
```

---

## 16 · Expose edge-web on a NodePort

<p>Deployment <code>edge-web</code> (nginx, port 80) runs in namespace <code>ckab-net</code>.</p>
<p>Create Service <code>edge-web</code> of type <code>NodePort</code> in that namespace: port <code>80</code>, targetPort <code>80</code>, nodePort <code>30123</code>. Requests to <code>http://127.0.0.1:30123/</code> from this node must succeed.</p>

### Create the NodePort Service

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: Service
metadata: {name: edge-web, namespace: ckab-net}
spec:
  type: NodePort
  selector: {app: edge-web}
  ports:
  - name: http
    port: 80
    targetPort: 80
    nodePort: 30123
EOF
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:30123/ || true
```

---

## 17 · Admit only a labelled namespace to the API Service

<p>In namespace <code>ckab-net</code>, Deployment <code>api</code> and Service <code>api</code> (port 80) are running. A client exists in namespace <code>ckab-client</code>, which has the label <code>access=allowed</code>; another client is in <code>ckab-net</code> itself.</p>
<p>Create NetworkPolicy <code>api-from-allowed</code> in <code>ckab-net</code> that selects Pods with <code>app=api</code> and allows Ingress on TCP port <code>80</code> only from Pods in namespaces labelled <code>access=allowed</code>. Traffic from the client in <code>ckab-net</code> must be blocked.</p>

### Create the namespace-scoped ingress policy

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: api-from-allowed, namespace: ckab-net}
spec:
  podSelector: {matchLabels: {app: api}}
  policyTypes: ["Ingress"]
  ingress:
  - from:
    - namespaceSelector:
        matchLabels: {access: allowed}
    ports:
    - protocol: TCP
      port: 80
EOF
kubectl exec deployment/allowed-client -n ckab-client -- wget -q -T 3 -O - http://api.ckab-net.svc.cluster.local/ | head -2
```

---
