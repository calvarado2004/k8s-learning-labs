# CKA A — worked solutions

Original solutions for the K8s Learning Labs exercises. Try the task first;
then compare one valid approach. Equivalent valid answers may exist.

## 01 · Delegate Pod inventory to a ServiceAccount

<p>ServiceAccount <code>inventory-bot</code> exists in namespace <code>cka-access</code>. It only needs to inspect Pods in that namespace.</p>
<p>Create Role <code>pod-inventory</code> and RoleBinding <code>inventory-bot-binding</code> so the ServiceAccount can <code>get</code>, <code>list</code> and <code>watch</code> Pods in <code>cka-access</code>. It must not be able to delete Pods.</p>

### Grant read-only Pod access

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata: {name: pod-inventory, namespace: cka-access}
rules:
- apiGroups: [""]
  resources: [pods]
  verbs: [get, list, watch]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata: {name: inventory-bot-binding, namespace: cka-access}
subjects:
- kind: ServiceAccount
  name: inventory-bot
  namespace: cka-access
roleRef:
  kind: Role
  name: pod-inventory
  apiGroup: rbac.authorization.k8s.io
EOF
kubectl auth can-i list pods -n cka-access --as=system:serviceaccount:cka-access:inventory-bot
```

---

## 02 · Give a group read-only node visibility

<p>Members of group <code>platform:viewers</code> need read-only access to Nodes across the cluster.</p>
<p>Create ClusterRole <code>node-inventory</code> allowing <code>get</code>, <code>list</code> and <code>watch</code> on Nodes only, then bind it to group <code>platform:viewers</code> with ClusterRoleBinding <code>platform-node-viewers</code>. They must not be able to update or delete Nodes.</p>

### Create the ClusterRole and binding

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRole
metadata: {name: node-inventory}
rules:
- apiGroups: [""]
  resources: [nodes]
  verbs: [get, list, watch]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRoleBinding
metadata: {name: platform-node-viewers}
subjects:
- kind: Group
  name: platform:viewers
  apiGroup: rbac.authorization.k8s.io
roleRef:
  kind: ClusterRole
  name: node-inventory
  apiGroup: rbac.authorization.k8s.io
EOF
kubectl auth can-i list nodes --as=platform-user --as-group=platform:viewers
```

---

## 03 · Save an etcd snapshot

<p>Take a consistent etcd snapshot and save it as <code>/course/cka/03/etcd-backup.db</code>. The control-plane etcd listens on <code>https://127.0.0.1:2379</code>; use the kubeadm-managed CA and server certificate/key from <code>/etc/kubernetes/pki/etcd</code>.</p>
<p>The file must be a valid etcd snapshot that can be inspected with <code>etcdctl snapshot status</code>.</p>

### Create the snapshot

```bash
sudo mkdir -p /course/cka/03 && sudo chmod 777 /course/cka/03
sudo ETCDCTL_API=3 etcdctl --endpoints=https://127.0.0.1:2379 --cacert=/etc/kubernetes/pki/etcd/ca.crt --cert=/etc/kubernetes/pki/etcd/server.crt --key=/etc/kubernetes/pki/etcd/server.key snapshot save /course/cka/03/etcd-backup.db
sudo chmod 644 /course/cka/03/etcd-backup.db
ETCDCTL_API=3 etcdctl snapshot status /course/cka/03/etcd-backup.db
```

---

## 04 · Install the audit-board Helm chart

<p>Install the local chart at <code>/course/cka/04/audit-board</code> as release <code>audit-board</code> in namespace <code>cka-helm</code>. Use three replicas and image tag <code>1.27</code>.</p>
<p>Its Deployment is named <code>audit-board</code> and must be Ready. The release must remain installed in <code>cka-helm</code>.</p>

### Install the chart

```bash
helm upgrade --install audit-board /course/cka/04/audit-board -n cka-helm --create-namespace --set replicaCount=3 --set image.tag=1.27 --wait --timeout 2m
```

---

## 05 · Apply the site-config overlay

<p>Apply the Kustomize overlay at <code>/course/cka/05/site-config</code>. It must produce Deployment <code>site-config</code> in namespace <code>cka-kustomize</code> with two replicas and container image <code>nginx:1.27</code>.</p>
<p>The overlay also adds the label <code>managed-by=kustomize</code> to the Deployment. Do not edit the base namespace to fit the overlay.</p>

### Render and apply

```bash
kubectl create namespace cka-kustomize --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -k /course/cka/05/site-config
kubectl rollout status deployment/site-config -n cka-kustomize
```

---

## 06 · Install a governance custom resource

<p>Install the CRD defined in <code>/course/cka/06/compliance-crd.yaml</code>, then create a custom resource <code>monthly-review</code> in namespace <code>cka-governance</code>.</p>
<p>Use <code>apiVersion: governance.labs/v1</code>, kind <code>ComplianceCheck</code>, with <code>spec.interval: monthly</code> and <code>spec.owner: platform-team</code>. Wait until the CRD is Established first.</p>

### Install the CRD and object

```bash
kubectl apply -f /course/cka/06/compliance-crd.yaml
kubectl wait --for=condition=Established crd/compliancechecks.governance.labs --timeout=60s
cat <<'EOF' | kubectl apply -f -
apiVersion: governance.labs/v1
kind: ComplianceCheck
metadata:
  name: monthly-review
  namespace: cka-governance
spec:
  interval: monthly
  owner: platform-team
EOF
```

---

## 07 · Plan a highly available kubeadm control plane

<p>Complete the file <code>/course/cka/07/kubeadm-ha.yaml</code> for a kubeadm ClusterConfiguration. Use Kubernetes <code>v1.37.4</code>, advertise the API endpoint <code>api.labs.local:6443</code>, and use Pod subnet <code>10.244.0.0/16</code> and Service subnet <code>10.96.0.0/12</code>.</p>
<p>The result must be a valid kubeadm configuration with a <code>ClusterConfiguration</code> document; setting <code>controlPlaneEndpoint</code> is what lets multiple control-plane nodes share one endpoint.</p>

### Write the configuration

```bash
cat > /course/cka/07/kubeadm-ha.yaml <<'EOF'
apiVersion: kubeadm.k8s.io/v1beta4
kind: ClusterConfiguration
kubernetesVersion: v1.37.4
controlPlaneEndpoint: api.labs.local:6443
networking:
  podSubnet: 10.244.0.0/16
  serviceSubnet: 10.96.0.0/12
EOF
kubectl version --client -o yaml | head
```

---

## 08 · Report control-plane certificate expiry

<p>Run kubeadm's certificate-expiry check on this control plane and save its full text output to <code>/course/cka/08/certificates.txt</code>.</p>
<p>The file must include the certificate names and their expiry information. Use the existing cluster certificates; do not renew them.</p>

### Capture the report

```bash
sudo mkdir -p /course/cka/08 && sudo chmod 777 /course/cka/08
sudo kubeadm certs check-expiration > /course/cka/08/certificates.txt
head -12 /course/cka/08/certificates.txt
```

---

## 09 · Mount a persistent library volume

<p>The cluster has a 1Gi PersistentVolume named <code>library-store</code>. In namespace <code>cka-storage</code>, create PVC <code>library-claim</code> for <code>500Mi</code>, ReadWriteOnce, with <code>storageClassName: ""</code>.</p>
<p>Then create Pod <code>catalog-reader</code> using <code>busybox:1.36</code> (run <code>sleep 3600</code>) and mount the claim at <code>/library</code>. The claim must be Bound and the Pod Running.</p>

### Create the claim and reader Pod

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {name: library-claim, namespace: cka-storage}
spec:
  accessModes: [ReadWriteOnce]
  storageClassName: ""
  resources: {requests: {storage: 500Mi}}
---
apiVersion: v1
kind: Pod
metadata: {name: catalog-reader, namespace: cka-storage}
spec:
  containers:
  - name: reader
    image: busybox:1.36
    command: ["sh", "-c", "sleep 3600"]
    volumeMounts: [{name: library, mountPath: /library}]
  volumes:
  - name: library
    persistentVolumeClaim: {claimName: library-claim}
EOF
kubectl wait --for=jsonpath='{.status.phase}'=Bound pvc/library-claim -n cka-storage --timeout=60s
kubectl wait --for=condition=Ready pod/catalog-reader -n cka-storage --timeout=120s
```

---

## 10 · Configure delayed binding with a StorageClass

<p>A PersistentVolume <code>report-store</code> is already labelled with StorageClass <code>deferred-reports</code>. Create StorageClass <code>deferred-reports</code> using provisioner <code>kubernetes.io/no-provisioner</code>, <code>volumeBindingMode: WaitForFirstConsumer</code> and <code>reclaimPolicy: Retain</code>.</p>
<p>Then create PVC <code>report-claim</code> in namespace <code>cka-storage</code>, 500Mi ReadWriteOnce, using that class. Also create Pod <code>report-reader</code> with <code>busybox:1.36</code> (<code>sleep 3600</code>) that mounts the claim at <code>/reports</code>. The claim must bind and the Pod run.</p>

### Create the StorageClass, PVC and Pod

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata: {name: deferred-reports}
provisioner: kubernetes.io/no-provisioner
volumeBindingMode: WaitForFirstConsumer
reclaimPolicy: Retain
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {name: report-claim, namespace: cka-storage}
spec:
  accessModes: [ReadWriteOnce]
  storageClassName: deferred-reports
  resources: {requests: {storage: 500Mi}}
---
apiVersion: v1
kind: Pod
metadata: {name: report-reader, namespace: cka-storage}
spec:
  containers:
  - name: reader
    image: busybox:1.36
    command: ["sh", "-c", "sleep 3600"]
    volumeMounts: [{name: reports, mountPath: /reports}]
  volumes:
  - name: reports
    persistentVolumeClaim: {claimName: report-claim}
EOF
kubectl wait --for=jsonpath='{.status.phase}'=Bound pvc/report-claim -n cka-storage --timeout=120s
kubectl wait --for=condition=Ready pod/report-reader -n cka-storage --timeout=120s
```

---

## 11 · Roll payments back to a known good release

<p>Deployment <code>payments-api</code> in namespace <code>cka-workloads</code> has been updated twice since its first known-good release. Roll it back to <b>revision 1</b> and wait for the Deployment to become Ready again.</p>

### Roll back

```bash
kubectl rollout history deployment/payments-api -n cka-workloads
kubectl rollout undo deployment/payments-api -n cka-workloads --to-revision=1
kubectl rollout status deployment/payments-api -n cka-workloads --timeout=120s
```

---

## 12 · Autoscale the render workers

<p>Deployment <code>render-worker</code> in namespace <code>cka-workloads</code> has a CPU request on its container. Create a HorizontalPodAutoscaler <code>render-hpa</code> for it using <code>autoscaling/v2</code>:</p>
<ul><li>minimum 2, maximum 5 replicas,</li><li>target 60% average CPU utilisation.</li></ul>
<p>The HPA must target the Deployment's scale subresource and be accepted by the controller.</p>

### Create the HPA

```bash
kubectl autoscale deployment render-worker -n cka-workloads --name=render-hpa --min=2 --max=5 --cpu-percent=60 --dry-run=client -o yaml | kubectl apply -f -
```

---

## 13 · Pin a cache Pod to a fast node

<p>Label node <code>labs-worker-1</code> with <code>tier=fast</code>. Then create Pod <code>fast-cache</code> in namespace <code>cka-scheduling</code>, image <code>busybox:1.36</code>, running <code>sleep 3600</code>.</p>
<p>Give it a required node affinity for <code>tier=fast</code> using a node selector term with matchExpressions. It must be Running on <code>labs-worker-1</code>.</p>

### Label the node and create the Pod

```bash
kubectl label node labs-worker-1 tier=fast --overwrite
cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata: {name: fast-cache, namespace: cka-scheduling}
spec:
  containers:
  - name: cache
    image: busybox:1.36
    command: ["sh", "-c", "sleep 3600"]
  affinity:
    nodeAffinity:
      requiredDuringSchedulingIgnoredDuringExecution:
        nodeSelectorTerms:
        - matchExpressions:
          - key: tier
            operator: In
            values: [fast]
EOF
kubectl wait --for=condition=Ready pod/fast-cache -n cka-scheduling --timeout=90s
```

---

## 14 · Repair checkout-worker from its logs

<p>Deployment <code>checkout-worker</code> in namespace <code>cka-troubleshoot</code> is crash-looping. Inspect its Pods and logs, then repair it so it has 2 available replicas.</p>
<p>The worker expects JSON configuration at <code>/etc/checkout/config.json</code> containing <code>retryLimit: 4</code>. A suitable file is at <code>/course/cka/14/config.json</code>. Keep the Deployment name and its <code>busybox:1.36</code> image; you may add a ConfigMap and volume mount.</p>

### Provide the missing configuration

```bash
kubectl create configmap checkout-config -n cka-troubleshoot --from-file=config.json=/course/cka/14/config.json
kubectl patch deployment checkout-worker -n cka-troubleshoot --type=json -p='[{"op":"add","path":"/spec/template/spec/volumes","value":[{"name":"checkout-config","configMap":{"name":"checkout-config"}}]},{"op":"add","path":"/spec/template/spec/containers/0/volumeMounts","value":[{"name":"checkout-config","mountPath":"/etc/checkout","readOnly":true}]}]'
kubectl rollout status deployment/checkout-worker -n cka-troubleshoot --timeout=120s
```

---

## 15 · Repair payment service discovery

<p>Pod <code>netcheck</code> in namespace <code>cka-troubleshoot</code> cannot reach <code>http://payments-api.cka-troubleshoot.svc.cluster.local</code>. Visit the Service <code>payments-api</code>, its EndpointSlices and the Deployment <code>payments-api</code> to find the mistakes.</p>
<p>Repair the Service so the URL resolves and returns the nginx welcome page from the existing <code>payments-api</code> Pods. Do not change the Deployment; the Service must keep port 80. DNS resolution of the Service name is part of the check.</p>

### Fix the selector and target port

```bash
kubectl patch service payments-api -n cka-troubleshoot --type=merge -p '{"spec":{"selector":{"app":"payments-api","tier":"api"},"ports":[{"name":"http","port":80,"protocol":"TCP","targetPort":80}]}}'
kubectl get endpointslice -n cka-troubleshoot -l kubernetes.io/service-name=payments-api
kubectl exec netcheck -n cka-troubleshoot -- wget -q -T3 -O- http://payments-api.cka-troubleshoot.svc.cluster.local
```

---

## 16 · Restrict the database to API traffic

<p>Namespace <code>cka-net</code> has Pods <code>api</code> (label <code>app=api</code>), <code>database</code> (<code>app=database</code>) and <code>outsider</code> (<code>app=outsider</code>). Service <code>database</code> exposes the database on TCP port 80.</p>
<p>Create NetworkPolicy <code>database-allow-api</code> that selects the database Pods, allows Ingress only from Pods labelled <code>app=api</code> on TCP port 80, and blocks traffic from <code>outsider</code>.</p>

### Apply the NetworkPolicy

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: database-allow-api, namespace: cka-net}
spec:
  podSelector:
    matchLabels: {app: database}
  policyTypes: [Ingress]
  ingress:
  - from:
    - podSelector: {matchLabels: {app: api}}
    ports:
    - protocol: TCP
      port: 80
EOF
```

---

## 17 · Route traffic through the Gateway API

<p>Namespace <code>cka-gateway</code> contains Deployment and Service <code>hello</code> (port 80). The cluster has GatewayClass <code>nginx</code>.</p>
<p>Create Gateway <code>edge</code> in that namespace with <code>gatewayClassName: nginx</code> and one HTTP listener on port 80, allowed to attach routes from the same namespace. Create HTTPRoute <code>hello-route</code> with hostname <code>hello.labs.local</code>, a Prefix path <code>/</code>, parentRef to <code>edge</code>, and backend Service <code>hello</code> port 80. The Gateway and route must be accepted.</p>

### Create the Gateway and HTTPRoute

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: gateway.networking.k8s.io/v1
kind: Gateway
metadata: {name: edge, namespace: cka-gateway}
spec:
  gatewayClassName: nginx
  listeners:
  - name: http
    protocol: HTTP
    port: 80
    allowedRoutes:
      namespaces:
        from: Same
---
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata: {name: hello-route, namespace: cka-gateway}
spec:
  parentRefs:
  - name: edge
  hostnames: [hello.labs.local]
  rules:
  - matches:
    - path: {type: PathPrefix, value: /}
    backendRefs:
    - name: hello
      port: 80
EOF
kubectl get gateway,httproute -n cka-gateway
```

---
