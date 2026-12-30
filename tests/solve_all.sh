#!/usr/bin/env bash
# Reference answers for the 17 original CKAD exercises.
set -Eeuo pipefail
say() { printf '\n\033[1;36m[%s]\033[0m %s\n' "$1" "$2"; }
say 01 "Ship the greeting image"
cat > /course/ckad/01/Dockerfile <<'EOF'
FROM busybox:1.36
COPY index.html /var/www/index.html
WORKDIR /var/www
USER 10001
EXPOSE 8080
CMD ["busybox", "httpd", "-f", "-p", "8080"]
EOF
cd /course/ckad/01 && sudo docker build -t registry.labs.local:5000/ckad/greeter:v1 . && sudo docker push registry.labs.local:5000/ckad/greeter:v1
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
say 02 "Fix the inventory CronJob"
kubectl patch cronjob inventory-sync -n ckad-jobs --type=merge -p '{"spec":{"schedule":"*/15 * * * *","concurrencyPolicy":"Forbid","successfulJobsHistoryLimit":2,"failedJobsHistoryLimit":1}}'
say 03 "Add a checkout log sidecar"
kubectl patch deployment checkout -n ckad-patterns --type=json -p='[{"op":"add","path":"/spec/template/spec/volumes","value":[{"name":"checkout-logs","emptyDir":{}}]},{"op":"add","path":"/spec/template/spec/containers/0/volumeMounts","value":[{"name":"checkout-logs","mountPath":"/var/log/checkout"}]},{"op":"add","path":"/spec/template/spec/containers/-","value":{"name":"log-tail","image":"busybox:1.36","command":["/bin/sh","-c","tail -F /var/log/checkout/access.log"],"volumeMounts":[{"name":"checkout-logs","mountPath":"/var/log/checkout"}]}}]'
kubectl rollout status deployment/checkout -n ckad-patterns
say 04 "Generate a report with an initContainer"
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
say 05 "Bind a claim to a static volume"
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
say 06 "Roll the catalog forward safely"
kubectl patch deployment catalog -n ckad-deploy --type=merge -p '{"spec":{"strategy":{"type":"RollingUpdate","rollingUpdate":{"maxSurge":1,"maxUnavailable":0}}}}'
kubectl set image deployment/catalog web=nginx:1.27 -n ckad-deploy
kubectl rollout status deployment/catalog -n ckad-deploy --timeout=120s
say 07 "Cut over to the green release"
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
say 08 "Install the ledger Helm chart"
helm upgrade --install ledger /course/ckad/08/ledger -n ckad-helm --create-namespace --set replicaCount=2 --set image.tag=1.27-alpine --wait --timeout 2m
say 09 "Repair and apply a Kustomize overlay"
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
say 10 "Give edge-gateway health probes"
kubectl patch deployment edge-gateway -n ckad-observe --type=json -p='[{"op":"add","path":"/spec/template/spec/containers/0/startupProbe","value":{"httpGet":{"path":"/healthz","port":80},"periodSeconds":2,"failureThreshold":20}},{"op":"add","path":"/spec/template/spec/containers/0/readinessProbe","value":{"httpGet":{"path":"/ready","port":80},"periodSeconds":5}},{"op":"add","path":"/spec/template/spec/containers/0/livenessProbe","value":{"httpGet":{"path":"/live","port":80},"periodSeconds":10}}]'
kubectl rollout status deployment/edge-gateway -n ckad-observe
say 11 "Find the retry code in the logs"
kubectl logs batch-reader -n ckad-observe | grep WARN
kubectl logs batch-reader -n ckad-observe | sed -n 's/.*code=\([^ ]*\).*/\1/p' | tr -d '\n' > /course/ckad/11/code.txt
say 12 "Configure Storefront from ConfigMap and Secret"
kubectl create secret generic storefront-secret -n ckad-config --from-file=DISCOUNT_CODE=/course/ckad/12/discount.txt --dry-run=client -o yaml | kubectl apply -f -
kubectl patch deployment storefront-api -n ckad-config --type=json -p='[{"op":"add","path":"/spec/template/spec/volumes","value":[{"name":"storefront-settings","configMap":{"name":"storefront-settings"}}]},{"op":"add","path":"/spec/template/spec/containers/0/env","value":[{"name":"CURRENCY","valueFrom":{"configMapKeyRef":{"name":"storefront-settings","key":"CURRENCY"}}},{"name":"DISCOUNT_CODE","valueFrom":{"secretKeyRef":{"name":"storefront-secret","key":"DISCOUNT_CODE"}}}]},{"op":"add","path":"/spec/template/spec/containers/0/volumeMounts","value":[{"name":"storefront-settings","mountPath":"/etc/storefront-settings","readOnly":true}]}]'
kubectl rollout status deployment/storefront-api -n ckad-config
say 13 "Harden the billing Pod identity"
kubectl create serviceaccount billing-sa -n ckad-security
kubectl patch deployment billing-api -n ckad-security --type=merge -p '{"spec":{"template":{"spec":{"serviceAccountName":"billing-sa","automountServiceAccountToken":false,"securityContext":{"runAsNonRoot":true,"runAsUser":20001},"containers":[{"name":"api","image":"busybox:1.36","command":["/bin/sh","-c","sleep 3600"],"securityContext":{"readOnlyRootFilesystem":true,"allowPrivilegeEscalation":false,"capabilities":{"drop":["ALL"]},"seccompProfile":{"type":"RuntimeDefault"}}}]}}}}'
kubectl rollout status deployment/billing-api -n ckad-security
say 14 "Budget a reporting Deployment"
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
say 15 "Use a custom resource"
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
say 16 "Publish the cafe through Ingress"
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
say 17 "Restrict traffic to the backend"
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
