#!/usr/bin/env python3
"""Seed the 17 original CKAD exercises. Run as root via setup/seed-lab.sh --reset."""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from seedlib import (create_namespaces, apply_yaml, cleanup_learning_state, kube,
                     log, make_writable, set_ingress_nodeports, wait_pod, wait_rollout, write_tree)

NAMESPACES = ["ckad-build", "ckad-jobs", "ckad-patterns", "ckad-storage", "ckad-deploy",
              "ckad-helm", "ckad-kustomize", "ckad-observe", "ckad-config", "ckad-security",
              "ckad-scale", "ckad-extend", "ckad-net"]


def main() -> None:
    cleanup_learning_state()
    create_namespaces({n: None for n in NAMESPACES})
    write_tree("/lab/setup/ckad-course", "/course/ckad")
    make_writable("/course")
    set_ingress_nodeports(30080)
    log("applying CKAD starting state")

    # 02 - a deliberately under-specified CronJob.
    apply_yaml('''apiVersion: batch/v1
kind: CronJob
metadata:
  name: inventory-sync
  namespace: ckad-jobs
spec:
  schedule: "0 2 * * *"
  concurrencyPolicy: Allow
  successfulJobsHistoryLimit: 3
  failedJobsHistoryLimit: 3
  jobTemplate:
    spec:
      template:
        spec:
          restartPolicy: OnFailure
          containers:
          - name: counter
            image: busybox:1.36
            command: ["/bin/sh", "-c", "echo inventory-check"]
''')

    # 03 - checkout with a single app container to which a sidecar must be added.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata:
  name: checkout
  namespace: ckad-patterns
spec:
  replicas: 1
  selector:
    matchLabels: {app: checkout}
  template:
    metadata:
      labels: {app: checkout}
    spec:
      containers:
      - name: api
        image: busybox:1.36
        command: ["/bin/sh", "-c", "mkdir -p /var/log/checkout; while true; do date >> /var/log/checkout/access.log; sleep 20; done"]
''')
    wait_rollout("checkout", "ckad-patterns")

    # 05 - a static PersistentVolume awaiting a claim.
    apply_yaml('''apiVersion: v1
kind: PersistentVolume
metadata:
  name: media-store
spec:
  capacity:
    storage: 1Gi
  accessModes: [ReadWriteOnce]
  persistentVolumeReclaimPolicy: Retain
  storageClassName: ""
  hostPath:
    path: /srv/ckad-media
    type: DirectoryOrCreate
''')

    # 06 - catalog to be rolled forward.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata:
  name: catalog
  namespace: ckad-deploy
spec:
  replicas: 3
  selector:
    matchLabels: {app: catalog}
  template:
    metadata:
      labels: {app: catalog}
    spec:
      containers:
      - name: web
        image: nginx:1.25
        ports:
        - containerPort: 80
''')
    wait_rollout("catalog", "ckad-deploy")

    # 07 - blue release and its Service.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata:
  name: checkout-blue
  namespace: ckad-deploy
spec:
  replicas: 2
  selector:
    matchLabels: {app: checkout, track: blue}
  template:
    metadata:
      labels: {app: checkout, track: blue}
    spec:
      containers:
      - name: web
        image: nginx:1.25
        ports:
        - containerPort: 80
---
apiVersion: v1
kind: Service
metadata:
  name: checkout-svc
  namespace: ckad-deploy
spec:
  selector: {app: checkout, track: blue}
  ports:
  - name: http
    port: 80
    targetPort: 80
''')
    wait_rollout("checkout-blue", "ckad-deploy")

    # 10 - NGINX endpoints and the Deployment without probes.
    apply_yaml('''apiVersion: v1
kind: ConfigMap
metadata:
  name: edge-nginx
  namespace: ckad-observe
data:
  default.conf: |
    server {
      listen 80;
      location = /healthz { return 200 "ok\\n"; }
      location = /ready { return 200 "ready\\n"; }
      location = /live { return 200 "alive\\n"; }
      location / { return 200 "edge-gateway\\n"; }
    }
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: edge-gateway
  namespace: ckad-observe
spec:
  replicas: 1
  selector:
    matchLabels: {app: edge-gateway}
  template:
    metadata:
      labels: {app: edge-gateway}
    spec:
      volumes:
      - name: nginx-config
        configMap:
          name: edge-nginx
          items: [{key: default.conf, path: default.conf}]
      containers:
      - name: edge
        image: nginx:1.27-alpine
        ports:
        - containerPort: 80
        volumeMounts:
        - name: nginx-config
          mountPath: /etc/nginx/conf.d/default.conf
          subPath: default.conf
          readOnly: true
''')
    wait_rollout("edge-gateway", "ckad-observe")

    # 11 - logs with a discoverable warning code.
    apply_yaml('''apiVersion: v1
kind: Pod
metadata:
  name: batch-reader
  namespace: ckad-observe
spec:
  restartPolicy: Never
  containers:
  - name: reader
    image: busybox:1.36
    command: ["/bin/sh", "-c", "echo 'INFO loading batch'; echo 'WARN retry code=BIRCH-47'; echo 'INFO done'; sleep 3600"]
''')
    wait_pod("batch-reader", "ckad-observe")

    # 12 - ConfigMap and Deployment waiting for a Secret and environment wiring.
    apply_yaml('''apiVersion: v1
kind: ConfigMap
metadata:
  name: storefront-settings
  namespace: ckad-config
data:
  CURRENCY: USD
  STORE_NAME: Meridian Market
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: storefront-api
  namespace: ckad-config
spec:
  replicas: 1
  selector:
    matchLabels: {app: storefront-api}
  template:
    metadata:
      labels: {app: storefront-api}
    spec:
      containers:
      - name: api
        image: busybox:1.36
        command: ["/bin/sh", "-c", "sleep 3600"]
''')
    wait_rollout("storefront-api", "ckad-config")

    # 13 - a Deployment with a default identity and no Pod hardening yet.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata:
  name: billing-api
  namespace: ckad-security
spec:
  replicas: 1
  selector:
    matchLabels: {app: billing-api}
  template:
    metadata:
      labels: {app: billing-api}
    spec:
      containers:
      - name: api
        image: busybox:1.36
        command: ["/bin/sh", "-c", "sleep 3600"]
''')
    wait_rollout("billing-api", "ckad-security")

    # 16 - cafe Service that an Ingress will expose.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata:
  name: cafe
  namespace: ckad-net
spec:
  replicas: 2
  selector:
    matchLabels: {app: cafe}
  template:
    metadata:
      labels: {app: cafe}
    spec:
      containers:
      - name: web
        image: nginx:1.27-alpine
        ports:
        - containerPort: 80
---
apiVersion: v1
kind: Service
metadata:
  name: cafe
  namespace: ckad-net
spec:
  selector: {app: cafe}
  ports:
  - name: http
    port: 80
    targetPort: 80
''')
    wait_rollout("cafe", "ckad-net")

    # 17 - three Pod groups for the NetworkPolicy exercise.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata: {name: frontend, namespace: ckad-net}
spec:
  replicas: 1
  selector: {matchLabels: {app: frontend}}
  template:
    metadata: {labels: {app: frontend}}
    spec:
      containers:
      - name: pod
        image: busybox:1.36
        command: ["/bin/sh", "-c", "sleep 3600"]
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: backend, namespace: ckad-net}
spec:
  replicas: 1
  selector: {matchLabels: {app: backend}}
  template:
    metadata: {labels: {app: backend}}
    spec:
      containers:
      - name: web
        image: nginx:1.27-alpine
        ports: [{containerPort: 80}]
---
apiVersion: v1
kind: Service
metadata: {name: backend, namespace: ckad-net}
spec:
  selector: {app: backend}
  ports: [{name: http, port: 80, targetPort: 80}]
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: outsider, namespace: ckad-net}
spec:
  replicas: 1
  selector: {matchLabels: {app: outsider}}
  template:
    metadata: {labels: {app: outsider}}
    spec:
      containers:
      - name: pod
        image: busybox:1.36
        command: ["/bin/sh", "-c", "sleep 3600"]
''')
    for dep in ("frontend", "backend", "outsider"):
        wait_rollout(dep, "ckad-net")

    log("CKAD starting state ready (17 exercises)")
    print("SEED_CKAD_OK")


if __name__ == "__main__":
    main()
    Path("/opt/k8s-learning-lab/active-lab").write_text("ckad\n")
