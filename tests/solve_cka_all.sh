#!/usr/bin/env bash
# Reference answers for the 17 original CKA exercises.
set -Eeuo pipefail
say() { printf '\n\033[1;36m[%s]\033[0m %s\n' "$1" "$2"; }
say 01 "Delegate Pod inventory to a ServiceAccount"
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
say 02 "Give a group read-only node visibility"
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
say 03 "Save an etcd snapshot"
sudo mkdir -p /course/cka/03 && sudo chmod 777 /course/cka/03
sudo ETCDCTL_API=3 etcdctl --endpoints=https://127.0.0.1:2379 --cacert=/etc/kubernetes/pki/etcd/ca.crt --cert=/etc/kubernetes/pki/etcd/server.crt --key=/etc/kubernetes/pki/etcd/server.key snapshot save /course/cka/03/etcd-backup.db
sudo chmod 644 /course/cka/03/etcd-backup.db
ETCDCTL_API=3 etcdctl snapshot status /course/cka/03/etcd-backup.db
say 04 "Install the audit-board Helm chart"
helm upgrade --install audit-board /course/cka/04/audit-board -n cka-helm --create-namespace --set replicaCount=3 --set image.tag=1.27 --wait --timeout 2m
say 05 "Apply the site-config overlay"
kubectl create namespace cka-kustomize --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -k /course/cka/05/site-config
kubectl rollout status deployment/site-config -n cka-kustomize
say 06 "Install a governance custom resource"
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
say 07 "Plan a highly available kubeadm control plane"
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
say 08 "Report control-plane certificate expiry"
sudo mkdir -p /course/cka/08 && sudo chmod 777 /course/cka/08
sudo kubeadm certs check-expiration > /course/cka/08/certificates.txt
head -12 /course/cka/08/certificates.txt
say 09 "Mount a persistent library volume"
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
say 10 "Configure delayed binding with a StorageClass"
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
say 11 "Roll payments back to a known good release"
kubectl rollout history deployment/payments-api -n cka-workloads
kubectl rollout undo deployment/payments-api -n cka-workloads --to-revision=1
kubectl rollout status deployment/payments-api -n cka-workloads --timeout=120s
say 12 "Autoscale the render workers"
kubectl autoscale deployment render-worker -n cka-workloads --name=render-hpa --min=2 --max=5 --cpu-percent=60 --dry-run=client -o yaml | kubectl apply -f -
say 13 "Pin a cache Pod to a fast node"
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
say 14 "Repair checkout-worker from its logs"
kubectl create configmap checkout-config -n cka-troubleshoot --from-file=config.json=/course/cka/14/config.json
kubectl patch deployment checkout-worker -n cka-troubleshoot --type=json -p='[{"op":"add","path":"/spec/template/spec/volumes","value":[{"name":"checkout-config","configMap":{"name":"checkout-config"}}]},{"op":"add","path":"/spec/template/spec/containers/0/volumeMounts","value":[{"name":"checkout-config","mountPath":"/etc/checkout","readOnly":true}]}]'
kubectl rollout status deployment/checkout-worker -n cka-troubleshoot --timeout=120s
say 15 "Repair payment service discovery"
kubectl patch service payments-api -n cka-troubleshoot --type=merge -p '{"spec":{"selector":{"app":"payments-api","tier":"api"},"ports":[{"name":"http","port":80,"protocol":"TCP","targetPort":80}]}}'
kubectl get endpointslice -n cka-troubleshoot -l kubernetes.io/service-name=payments-api
kubectl exec netcheck -n cka-troubleshoot -- wget -q -T3 -O- http://payments-api.cka-troubleshoot.svc.cluster.local
say 16 "Restrict the database to API traffic"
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
say 17 "Route traffic through the Gateway API"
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
