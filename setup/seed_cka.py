#!/usr/bin/env python3
"""Seed the 17 original CKA exercises. Run as root via setup/cka-seed.sh --reset."""
from __future__ import annotations
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from seedlib import (create_namespaces, apply_yaml, cleanup_learning_state, kube,
                     log, make_writable, set_ingress_nodeports, wait_pod, wait_rollout, write_tree)

NAMESPACES = ["cka-access", "cka-helm", "cka-kustomize", "cka-governance", "cka-storage",
              "cka-workloads", "cka-scheduling", "cka-troubleshoot", "cka-net", "cka-gateway"]


def main() -> None:
    cleanup_learning_state()
    create_namespaces({n: None for n in NAMESPACES})
    write_tree("/lab/setup/cka-course", "/course/cka")
    make_writable("/course")
    set_ingress_nodeports(30080)
    log("applying CKA starting state")

    # 01 - ServiceAccount with no access yet.
    apply_yaml('''apiVersion: v1
kind: ServiceAccount
metadata:
  name: inventory-bot
  namespace: cka-access
''')

    # 09 - static PV for the claim exercise.
    apply_yaml('''apiVersion: v1
kind: PersistentVolume
metadata: {name: library-store}
spec:
  capacity: {storage: 1Gi}
  accessModes: [ReadWriteOnce]
  persistentVolumeReclaimPolicy: Retain
  storageClassName: ""
  hostPath: {path: /srv/cka-library, type: DirectoryOrCreate}
---
apiVersion: v1
kind: PersistentVolume
metadata: {name: report-store}
spec:
  capacity: {storage: 1Gi}
  accessModes: [ReadWriteOnce]
  persistentVolumeReclaimPolicy: Retain
  storageClassName: deferred-reports
  hostPath: {path: /srv/cka-reports, type: DirectoryOrCreate}
''')

    # 11 - three known revisions of payments-api.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata: {name: payments-api, namespace: cka-workloads}
spec:
  replicas: 2
  selector: {matchLabels: {app: payments-api}}
  template:
    metadata: {labels: {app: payments-api}}
    spec:
      containers:
      - name: web
        image: nginx:1.25
''')
    wait_rollout("payments-api", "cka-workloads")
    for tag in ("1.26", "1.27"):
        kube("set", "image", "deployment/payments-api", f"web=nginx:{tag}", "-n", "cka-workloads")
        kube("annotate", "deployment/payments-api", "-n", "cka-workloads",
             "kubernetes.io/change-cause=demo release " + tag, "--overwrite")
        wait_rollout("payments-api", "cka-workloads")

    # 12 - Deployment awaiting an HPA.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata: {name: render-worker, namespace: cka-workloads}
spec:
  replicas: 2
  selector: {matchLabels: {app: render-worker}}
  template:
    metadata: {labels: {app: render-worker}}
    spec:
      containers:
      - name: worker
        image: busybox:1.36
        command: ["/bin/sh", "-c", "sleep 3600"]
        resources:
          requests: {cpu: 50m, memory: 32Mi}
''')
    wait_rollout("render-worker", "cka-workloads")

    # 14 - a Deployment whose configuration file is missing (crash loop).
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata: {name: checkout-worker, namespace: cka-troubleshoot}
spec:
  replicas: 2
  selector: {matchLabels: {app: checkout-worker}}
  template:
    metadata: {labels: {app: checkout-worker}}
    spec:
      containers:
      - name: worker
        image: busybox:1.36
        command: ["/bin/sh", "-c", "cat /etc/checkout/config.json; sleep 3600"]
''')

    # 15 - nginx backend, client Pod, and a deliberately broken Service.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata: {name: payments-api, namespace: cka-troubleshoot}
spec:
  replicas: 2
  selector: {matchLabels: {app: payments-api, tier: api}}
  template:
    metadata:
      labels: {app: payments-api, tier: api, version: v1}
    spec:
      containers:
      - name: web
        image: nginx:1.27
        ports: [{name: web, containerPort: 80}]
---
apiVersion: v1
kind: Service
metadata: {name: payments-api, namespace: cka-troubleshoot}
spec:
  selector: {app: payments-api, tier: web}
  ports:
  - name: http
    port: 80
    targetPort: 8080
---
apiVersion: v1
kind: Pod
metadata: {name: netcheck, namespace: cka-troubleshoot}
spec:
  containers:
  - name: netcheck
    image: busybox:1.36
    command: ["/bin/sh", "-c", "sleep 3600"]
''')
    wait_rollout("payments-api", "cka-troubleshoot")
    wait_pod("netcheck", "cka-troubleshoot")

    # 16 - three Pod groups for the NetworkPolicy exercise.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata: {name: api, namespace: cka-net}
spec:
  replicas: 1
  selector: {matchLabels: {app: api}}
  template:
    metadata: {labels: {app: api}}
    spec:
      containers:
      - name: pod
        image: busybox:1.36
        command: ["/bin/sh", "-c", "sleep 3600"]
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: database, namespace: cka-net}
spec:
  replicas: 1
  selector: {matchLabels: {app: database}}
  template:
    metadata: {labels: {app: database}}
    spec:
      containers:
      - name: web
        image: nginx:1.27-alpine
        ports: [{containerPort: 80}]
---
apiVersion: v1
kind: Service
metadata: {name: database, namespace: cka-net}
spec:
  selector: {app: database}
  ports: [{name: http, port: 80, targetPort: 80}]
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: outsider, namespace: cka-net}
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
    for dep in ("api", "database", "outsider"):
        wait_rollout(dep, "cka-net")

    # 17 - Gateway API backend target.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata: {name: hello, namespace: cka-gateway}
spec:
  replicas: 2
  selector: {matchLabels: {app: hello}}
  template:
    metadata: {labels: {app: hello}}
    spec:
      containers:
      - name: web
        image: nginx:1.27
        ports: [{containerPort: 80}]
---
apiVersion: v1
kind: Service
metadata: {name: hello, namespace: cka-gateway}
spec:
  selector: {app: hello}
  ports: [{name: http, port: 80, targetPort: 80}]
''')
    wait_rollout("hello", "cka-gateway")

    log("CKA starting state ready (17 exercises)")
    print("SEED_CKA_OK")


if __name__ == "__main__":
    main()
    Path("/opt/k8s-learning-lab/active-lab").write_text("cka\n")
