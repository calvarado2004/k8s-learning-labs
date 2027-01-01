#!/usr/bin/env python3
"""Seed the 17 CKAD B exercises. Run as root via setup/ckadb-seed.sh --reset."""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from seedlib import (create_namespaces, apply_yaml, cleanup_learning_state, kube,
                     log, make_writable, set_ingress_nodeports, wait_pod, wait_rollout, write_tree)

NAMESPACES = ["ckadb-build", "ckadb-jobs", "ckadb-patterns", "ckadb-deploy",
              "ckadb-helm", "ckadb-observe", "ckadb-config", "ckadb-security", "ckadb-net"]


def main() -> None:
    cleanup_learning_state()
    create_namespaces({n: None for n in NAMESPACES})
    write_tree("/lab/setup/ckadb-course", "/course/ckadb")
    make_writable("/course")
    set_ingress_nodeports(30080)
    log("applying CKAD B starting state")

    # 05 - payments on revision 2 (nginx 1.31-alpine); the learner rolls back to 1.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata:
  name: payments
  namespace: ckadb-deploy
spec:
  replicas: 2
  selector:
    matchLabels: {app: payments}
  template:
    metadata:
      labels: {app: payments}
    spec:
      containers:
      - name: api
        image: nginx:1.30-alpine
        ports:
        - containerPort: 80
''')
    wait_rollout("payments", "ckadb-deploy")
    kube("set", "image", "deployment/payments", "api=nginx:1.31-alpine", "-n", "ckadb-deploy")
    wait_rollout("payments", "ckadb-deploy")

    # 08 - slow-api sleeps 15 seconds before busybox httpd serves /www.
    apply_yaml('''apiVersion: v1
kind: ConfigMap
metadata:
  name: slow-api-www
  namespace: ckadb-observe
data:
  healthz: "healthy"
  ready: "ready"
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: slow-api
  namespace: ckadb-observe
spec:
  replicas: 1
  selector:
    matchLabels: {app: slow-api}
  template:
    metadata:
      labels: {app: slow-api}
    spec:
      containers:
      - name: web
        image: busybox:1.36
        command: ["sh", "-c", "sleep 15; exec busybox httpd -f -p 8080 -h /www"]
        ports:
        - containerPort: 8080
        volumeMounts:
        - name: www
          mountPath: /www
      volumes:
      - name: www
        configMap:
          name: slow-api-www
''')
    wait_rollout("slow-api", "ckadb-observe")

    # 09 - pricing-worker reads a file name that does not exist -> CrashLoopBackOff.
    apply_yaml('''apiVersion: v1
kind: ConfigMap
metadata:
  name: pricing-config
  namespace: ckadb-observe
data:
  config.yaml: |
    currency=USD
    region=eu-west
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: pricing-worker
  namespace: ckadb-observe
spec:
  replicas: 1
  selector:
    matchLabels: {app: pricing-worker}
  template:
    metadata:
      labels: {app: pricing-worker}
    spec:
      containers:
      - name: worker
        image: busybox:1.36
        command: ["sh", "-c", "cat /etc/pricing/price-config.yaml && sleep 3600"]
        volumeMounts:
        - name: pricing
          mountPath: /etc/pricing
      volumes:
      - name: pricing
        configMap:
          name: pricing-config
''')

    # 11 - notifier reads its settings from a ConfigMap and an existing Secret.
    apply_yaml('''apiVersion: v1
kind: Secret
metadata:
  name: notifier-credentials
  namespace: ckadb-config
stringData:
  WEBHOOK_TOKEN: "whk_labs_2026"
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: notifier
  namespace: ckadb-config
spec:
  replicas: 1
  selector:
    matchLabels: {app: notifier}
  template:
    metadata:
      labels: {app: notifier}
    spec:
      containers:
      - name: app
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
''')
    wait_rollout("notifier", "ckadb-config")

    # 14 - token-client gets a Secret as env var and a 0400-mounted volume.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata:
  name: token-client
  namespace: ckadb-security
spec:
  replicas: 1
  selector:
    matchLabels: {app: token-client}
  template:
    metadata:
      labels: {app: token-client}
    spec:
      containers:
      - name: app
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
''')
    wait_rollout("token-client", "ckadb-security")

    # 15 - report Service has a wrong selector and targetPort; client is a probe Pod.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata:
  name: report
  namespace: ckadb-net
spec:
  replicas: 1
  selector:
    matchLabels: {app: report}
  template:
    metadata:
      labels: {app: report}
    spec:
      containers:
      - name: web
        image: nginx:1.30-alpine
        ports:
        - containerPort: 80
---
apiVersion: v1
kind: Service
metadata:
  name: report
  namespace: ckadb-net
spec:
  selector: {app: report-web}
  ports:
  - name: http
    port: 80
    targetPort: 8080
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: client
  namespace: ckadb-net
spec:
  replicas: 1
  selector:
    matchLabels: {app: client}
  template:
    metadata:
      labels: {app: client}
    spec:
      containers:
      - name: pod
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
''')
    wait_rollout("report", "ckadb-net")
    wait_rollout("client", "ckadb-net")

    # 16 - strict-client is the policy target; decoy is a service it must not reach.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata:
  name: strict-client
  namespace: ckadb-net
spec:
  replicas: 1
  selector:
    matchLabels: {app: strict-client}
  template:
    metadata:
      labels: {app: strict-client}
    spec:
      containers:
      - name: pod
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: decoy
  namespace: ckadb-net
spec:
  replicas: 1
  selector:
    matchLabels: {app: decoy}
  template:
    metadata:
      labels: {app: decoy}
    spec:
      containers:
      - name: web
        image: nginx:1.30-alpine
        ports:
        - containerPort: 80
---
apiVersion: v1
kind: Service
metadata:
  name: decoy
  namespace: ckadb-net
spec:
  selector: {app: decoy}
  ports:
  - name: http
    port: 80
    targetPort: 80
''')
    wait_rollout("strict-client", "ckadb-net")
    wait_rollout("decoy", "ckadb-net")

    # 17 - shop and support stand behind two path-based Ingress rules.
    apply_yaml('''apiVersion: v1
kind: ConfigMap
metadata:
  name: shop-index
  namespace: ckadb-net
data:
  index.html: "<h1>Shop portal</h1>"
---
apiVersion: v1
kind: ConfigMap
metadata:
  name: support-index
  namespace: ckadb-net
data:
  index.html: "<h1>Support desk</h1>"
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: shop
  namespace: ckadb-net
spec:
  replicas: 1
  selector:
    matchLabels: {app: shop}
  template:
    metadata:
      labels: {app: shop}
    spec:
      containers:
      - name: web
        image: nginx:1.30-alpine
        ports:
        - containerPort: 80
        volumeMounts:
        - name: page
          mountPath: /usr/share/nginx/html
      volumes:
      - name: page
        configMap:
          name: shop-index
---
apiVersion: v1
kind: Service
metadata:
  name: shop
  namespace: ckadb-net
spec:
  selector: {app: shop}
  ports:
  - name: http
    port: 80
    targetPort: 80
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: support
  namespace: ckadb-net
spec:
  replicas: 1
  selector:
    matchLabels: {app: support}
  template:
    metadata:
      labels: {app: support}
    spec:
      containers:
      - name: web
        image: nginx:1.30-alpine
        ports:
        - containerPort: 80
        volumeMounts:
        - name: page
          mountPath: /usr/share/nginx/html
      volumes:
      - name: page
        configMap:
          name: support-index
---
apiVersion: v1
kind: Service
metadata:
  name: support
  namespace: ckadb-net
spec:
  selector: {app: support}
  ports:
  - name: http
    port: 80
    targetPort: 80
''')
    wait_rollout("shop", "ckadb-net")
    wait_rollout("support", "ckadb-net")

    log("CKAD B starting state ready (17 exercises)")
    print("SEED_CKADB_OK")


if __name__ == "__main__":
    main()
    Path("/opt/k8s-learning-lab/active-lab").write_text("ckadb\n")
