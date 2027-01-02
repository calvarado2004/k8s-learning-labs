#!/usr/bin/env bash
# Reference answers for the 17 original CKAB exercises.
set -Eeuo pipefail
say() { printf '\n\033[1;36m[%s]\033[0m %s\n' "$1" "$2"; }
say 01 "Pin a node-local archive volume to one worker"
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
say 02 "Repair the legacy claim that cannot bind"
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
say 03 "Bind a dashboard reader to the view ClusterRole"
kubectl create rolebinding dashboard-reader-view -n ckab-arch --clusterrole=view --serviceaccount=ckab-arch:dashboard-reader
kubectl auth can-i list pods -n ckab-arch --as=system:serviceaccount:ckab-arch:dashboard-reader
kubectl auth can-i list pods -n kube-system --as=system:serviceaccount:ckab-arch:dashboard-reader || true
say 04 "Issue a certificate and kubeconfig for metrics-auditor"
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
cd /course/ckab/04
SERVER=$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')
CA=$(kubectl config view --raw --minify -o jsonpath='{.clusters[0].cluster.certificate-authority-data}')
echo $CA | base64 -d > metrics-auditor-ca.crt
kubectl config --kubeconfig=metrics-auditor.kubeconfig set-cluster kubernetes --server=$SERVER --certificate-authority=metrics-auditor-ca.crt --embed-certs=true
kubectl config --kubeconfig=metrics-auditor.kubeconfig set-credentials metrics-auditor --client-certificate=metrics-auditor.crt --client-key=metrics-auditor.key --embed-certs=true
kubectl config --kubeconfig=metrics-auditor.kubeconfig set-context metrics-auditor --cluster=kubernetes --user=metrics-auditor
kubectl config --kubeconfig=metrics-auditor.kubeconfig use-context metrics-auditor
kubectl --kubeconfig=metrics-auditor.kubeconfig get pods -n ckab-arch
say 05 "Mint a kubeadm join token and record the command"
mkdir -p /course/ckab/05
kubeadm token create --print-join-command --ttl 30m > /course/ckab/05/join-command.txt
cat /course/ckab/05/join-command.txt
say 06 "Turn on kubelet client certificate rotation"
sudo sed -i 's/rotateCertificates: false/rotateCertificates: true/' /var/lib/kubelet/config.yaml
sudo systemctl restart kubelet
kubectl get node labs-control
say 07 "Install the clock chart with Helm overrides"
helm upgrade --install clock /course/ckab/07/clock -n ckab-helm --create-namespace --set replicaCount=2 --set image.tag=1.31-alpine --wait --timeout 2m
kubectl rollout status deployment/clock -n ckab-helm --timeout=120s
say 08 "Repair the ledger Deployment's ConfigMap key"
kubectl patch deployment ledger-api -n ckab-trouble --type=json -p='[{"op":"replace","path":"/spec/template/spec/containers/0/env/0/valueFrom/configMapKeyRef/key","value":"LEDGER_DSN"}]'
kubectl rollout status deployment/ledger-api -n ckab-trouble --timeout=120s
say 09 "Repair the inventory Service selector"
kubectl patch service inventory -n ckab-trouble --type=merge -p '{"spec":{"selector":{"app":"inventory"}}}'
kubectl get endpoints inventory -n ckab-trouble
kubectl exec deployment/client -n ckab-trouble -- wget -q -T 3 -O - http://inventory.ckab-trouble.svc.cluster.local/ | head -3
say 10 "Right-size the report-jobs request to get it scheduled"
kubectl patch deployment report-jobs -n ckab-trouble --type=json -p='[{"op":"replace","path":"/spec/template/spec/containers/0/resources/requests/cpu","value":"250m"}]'
kubectl rollout status deployment/report-jobs -n ckab-trouble --timeout=120s
say 11 "Create the docs-site ConfigMap the Deployment needs"
kubectl create configmap docs-site-config -n ckab-trouble --from-file=index.html=/course/ckab/11/index.html --dry-run=client -o yaml | kubectl apply -f -
kubectl rollout status deployment/docs-site -n ckab-trouble --timeout=120s
say 12 "Spread two replicas with pod anti-affinity"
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
say 13 "Taint worker-2 and tolerate it for the ingest Deployment"
kubectl taint nodes labs-worker-2 dedicated=ingest:NoSchedule --overwrite
kubectl patch deployment ingest -n ckab-sched --type=json -p='[{"op":"add","path":"/spec/template/spec/tolerations","value":[{"key":"dedicated","operator":"Equal","value":"ingest","effect":"NoSchedule"}]},{"op":"add","path":"/spec/template/spec/nodeSelector","value":{"kubernetes.io/hostname":"labs-worker-2"}}]'
kubectl rollout status deployment/ingest -n ckab-sched --timeout=120s
say 14 "Give the critical batch a PriorityClass"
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
say 15 "Add a custom hosts entry to CoreDNS"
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
say 16 "Expose edge-web on a NodePort"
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
say 17 "Admit only a labelled namespace to the API Service"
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
