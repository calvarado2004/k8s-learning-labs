#!/usr/bin/env bash
# Reference answer: CKAD 01 — Ship the greeting image
set -Eeuo pipefail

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
