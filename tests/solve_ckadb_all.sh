#!/usr/bin/env bash
# Reference answers for the 17 original CKADB exercises.
set -Eeuo pipefail
say() { printf '\n\033[1;36m[%s]\033[0m %s\n' "$1" "$2"; }
say 01 "Build the staged status image"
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
say 02 "Collect on every node with a DaemonSet"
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
say 03 "Run the three-completion batch import"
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
say 04 "Give the reader a memory-backed scratch volume"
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
say 05 "Roll the payments release back"
kubectl rollout undo deployment/payments -n ckadb-deploy --to-revision=1
kubectl rollout status deployment/payments -n ckadb-deploy --timeout=120s
say 06 "Install the pulse chart with Helm overrides"
helm upgrade --install pulse /course/ckadb/06/pulse -n ckadb-helm --create-namespace --set replicaCount=3 --set image.tag=1.31-alpine --wait --timeout 2m
kubectl rollout status deployment/pulse -n ckadb-helm --timeout=120s
say 07 "Finish the cyan Kustomize overlay"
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
say 08 "Give the slow API a startup probe"
kubectl patch deployment slow-api -n ckadb-observe --type=json -p='[{"op":"add","path":"/spec/template/spec/containers/0/startupProbe","value":{"httpGet":{"path":"/healthz","port":8080},"periodSeconds":2,"failureThreshold":12}},{"op":"add","path":"/spec/template/spec/containers/0/readinessProbe","value":{"httpGet":{"path":"/ready","port":8080},"periodSeconds":5}}]'
kubectl rollout status deployment/slow-api -n ckadb-observe --timeout=180s
say 09 "Diagnose the pricing worker crash"
kubectl patch deployment pricing-worker -n ckadb-observe --type=json -p='[{"op":"replace","path":"/spec/template/spec/containers/0/command","value":["/bin/sh","-c","cat /etc/pricing/config.yaml && sleep 3600"]}]'
kubectl rollout status deployment/pricing-worker -n ckadb-observe --timeout=120s
say 10 "Replace the retired CronJob API"
sed -i 's#apiVersion: batch/v1beta1#apiVersion: batch/v1#' /course/ckadb/10/cronjob.yaml
kubectl apply -f /course/ckadb/10/cronjob.yaml
say 11 "Load the notifier settings with envFrom"
kubectl create configmap notifier-settings -n ckadb-config --from-env-file=/course/ckadb/11/settings.env --dry-run=client -o yaml | kubectl apply -f -
kubectl patch deployment notifier -n ckadb-config --type=json -p='[{"op":"add","path":"/spec/template/spec/containers/0/envFrom","value":[{"configMapRef":{"name":"notifier-settings"}},{"secretRef":{"name":"notifier-credentials"}}]}]'
kubectl rollout status deployment/notifier -n ckadb-config --timeout=120s
say 12 "Apply team defaults with a LimitRange"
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
say 13 "Let a ServiceAccount read Pods"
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
say 14 "Give the token client its Secret"
kubectl create secret generic api-token -n ckadb-security --from-file=token=/course/ckadb/14/token.txt --dry-run=client -o yaml | kubectl apply -f -
kubectl patch deployment token-client -n ckadb-security --type=json -p='[{"op":"add","path":"/spec/template/spec/containers/0/env","value":[{"name":"API_TOKEN","valueFrom":{"secretKeyRef":{"name":"api-token","key":"token"}}}]},{"op":"add","path":"/spec/template/spec/volumes","value":[{"name":"apitoken","secret":{"secretName":"api-token","defaultMode":256}}]},{"op":"add","path":"/spec/template/spec/containers/0/volumeMounts","value":[{"name":"apitoken","mountPath":"/etc/apitoken","readOnly":true}]}]'
kubectl rollout status deployment/token-client -n ckadb-security --timeout=120s
say 15 "Repair the report Service"
kubectl patch service report -n ckadb-net --type=merge -p '{"spec":{"selector":{"app":"report"},"ports":[{"name":"http","port":80,"targetPort":80}]}}'
kubectl get endpoints report -n ckadb-net
kubectl exec deployment/client -n ckadb-net -- wget -q -T 3 -O - http://report.ckadb-net.svc.cluster.local/ | head -3
say 16 "Lock down outbound traffic with an egress policy"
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
say 17 "Split the portal with path-based Ingress"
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
