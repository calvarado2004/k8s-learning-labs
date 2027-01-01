#!/usr/bin/env bash
# Reference answer: CKADB 01 — Build the staged status image
set -Eeuo pipefail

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
