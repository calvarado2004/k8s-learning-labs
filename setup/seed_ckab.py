#!/usr/bin/env python3
"""Seed the 17 CKAD B exercises. Run as root via setup/ckab-seed.sh --reset."""
from __future__ import annotations
import subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from seedlib import (create_namespaces, apply_yaml, cleanup_learning_state, kube,
                     log, make_writable, set_ingress_nodeports, wait_pod, wait_rollout, write_tree)

NAMESPACES = ["ckab-arch", "ckab-storage", "ckab-trouble", "ckab-sched", "ckab-net"]


def main() -> None:
    cleanup_learning_state()
    names = {n: None for n in NAMESPACES}
    names["ckab-client"] = {"access": "allowed"}
    create_namespaces(names)
    write_tree("/lab/setup/ckab-course", "/course/ckab")
    make_writable("/course")
    set_ingress_nodeports(30080)
    log("applying CKA B starting state")

    # 01 - the node-local PV mount path must already exist on the pinned worker.
    subprocess.run(["docker", "exec", "labs-worker-1", "mkdir", "-p", "/srv/ckab-archive"],
                   capture_output=True, timeout=30)

    # 01 - StorageClass archive (WaitForFirstConsumer); the PV/PVC/Pod are created by the learner.
    apply_yaml('''apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata: {name: archive}
provisioner: kubernetes.io/no-provisioner
volumeBindingMode: WaitForFirstConsumer
''')
    # 02 - a PV/SC that the pending claim should use, plus the Deployment that needs the claim.
    apply_yaml('''apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata: {name: legacy}
provisioner: kubernetes.io/no-provisioner
---
apiVersion: v1
kind: PersistentVolume
metadata: {name: legacy-store}
spec:
  capacity: {storage: 1Gi}
  accessModes: [ReadWriteOnce]
  persistentVolumeReclaimPolicy: Retain
  storageClassName: legacy
  hostPath: {path: /srv/ckab-legacy, type: DirectoryOrCreate}
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {name: legacy-claim, namespace: ckab-storage}
spec:
  accessModes: [ReadWriteOnce]
  storageClassName: standard
  resources: {requests: {storage: 1Gi}}
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: legacy-app, namespace: ckab-storage}
spec:
  replicas: 1
  selector: {matchLabels: {app: legacy-app}}
  template:
    metadata: {labels: {app: legacy-app}}
    spec:
      containers:
      - name: app
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
        volumeMounts: [{name: legacy, mountPath: /mnt/legacy}]
      volumes:
      - name: legacy
        persistentVolumeClaim: {claimName: legacy-claim}
''')
    # 03 - the ServiceAccount that needs a namespaced view binding.
    apply_yaml('''apiVersion: v1
kind: ServiceAccount
metadata: {name: dashboard-reader, namespace: ckab-arch}
''')
    # 06 - turn kubelet certificate rotation off for the exercise.
    kubelet = Path("/var/lib/kubelet/config.yaml")
    if kubelet.exists():
        text = kubelet.read_text().replace("rotateCertificates: true", "rotateCertificates: false")
        kubelet.write_text(text)
        subprocess.run(["systemctl", "restart", "kubelet"], capture_output=True, timeout=60)

    # 08 - ledger-api references a ConfigMap key that does not exist.
    apply_yaml('''apiVersion: v1
kind: ConfigMap
metadata: {name: ledger-config, namespace: ckab-trouble}
data:
  LEDGER_DSN: "postgres://ledger.labs.local:5432/ledger"
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: ledger-api, namespace: ckab-trouble}
spec:
  replicas: 1
  selector: {matchLabels: {app: ledger-api}}
  template:
    metadata: {labels: {app: ledger-api}}
    spec:
      containers:
      - name: api
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
        env:
        - name: DSN
          valueFrom:
            configMapKeyRef: {name: ledger-config, key: DSN}
''')
    # 09 - inventory Deployment + a broken Service selector + a probe client.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata: {name: inventory, namespace: ckab-trouble}
spec:
  replicas: 1
  selector: {matchLabels: {app: inventory}}
  template:
    metadata: {labels: {app: inventory}}
    spec:
      containers:
      - name: web
        image: nginx:1.30-alpine
        ports: [{containerPort: 80}]
---
apiVersion: v1
kind: Service
metadata: {name: inventory, namespace: ckab-trouble}
spec:
  selector: {app: inventory-api}
  ports: [{name: http, port: 80, targetPort: 80}]
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: client, namespace: ckab-trouble}
spec:
  replicas: 1
  selector: {matchLabels: {app: client}}
  template:
    metadata: {labels: {app: client}}
    spec:
      containers:
      - name: pod
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
''')
    wait_rollout("inventory", "ckab-trouble")
    wait_rollout("client", "ckab-trouble")

    # 10 - report-jobs asks for more CPU than any node has.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata: {name: report-jobs, namespace: ckab-trouble}
spec:
  replicas: 1
  selector: {matchLabels: {app: report-jobs}}
  template:
    metadata: {labels: {app: report-jobs}}
    spec:
      containers:
      - name: worker
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
        resources:
          requests: {cpu: "8"}
''')
    # 11 - docs-site mounts a ConfigMap that does not exist yet.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata: {name: docs-site, namespace: ckab-trouble}
spec:
  replicas: 1
  selector: {matchLabels: {app: docs-site}}
  template:
    metadata: {labels: {app: docs-site}}
    spec:
      containers:
      - name: web
        image: nginx:1.30-alpine
        volumeMounts: [{name: docs, mountPath: /usr/share/nginx/html}]
      volumes:
      - name: docs
        configMap: {name: docs-site-config}
''')
    # 12 - ingest Deployment that the learner will taint/tolerate/schedule.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata: {name: ingest, namespace: ckab-sched}
spec:
  replicas: 1
  selector: {matchLabels: {app: ingest}}
  template:
    metadata: {labels: {app: ingest}}
    spec:
      containers:
      - name: worker
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
''')
    wait_rollout("ingest", "ckab-sched")

    # 16 - edge-web Deployment to be exposed by the learner as NodePort 30123.
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata: {name: edge-web, namespace: ckab-net}
spec:
  replicas: 1
  selector: {matchLabels: {app: edge-web}}
  template:
    metadata: {labels: {app: edge-web}}
    spec:
      containers:
      - name: web
        image: nginx:1.30-alpine
        ports: [{containerPort: 80}]
''')
    wait_rollout("edge-web", "ckab-net")

    # 17 - api Service, a namespace client (allowed) and a same-namespace client (blocked).
    apply_yaml('''apiVersion: apps/v1
kind: Deployment
metadata: {name: api, namespace: ckab-net}
spec:
  replicas: 1
  selector: {matchLabels: {app: api}}
  template:
    metadata: {labels: {app: api}}
    spec:
      containers:
      - name: web
        image: nginx:1.30-alpine
        ports: [{containerPort: 80}]
---
apiVersion: v1
kind: Service
metadata: {name: api, namespace: ckab-net}
spec:
  selector: {app: api}
  ports: [{name: http, port: 80, targetPort: 80}]
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: blocked-client, namespace: ckab-net}
spec:
  replicas: 1
  selector: {matchLabels: {app: blocked-client}}
  template:
    metadata: {labels: {app: blocked-client}}
    spec:
      containers:
      - name: pod
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: allowed-client, namespace: ckab-client}
spec:
  replicas: 1
  selector: {matchLabels: {app: allowed-client}}
  template:
    metadata: {labels: {app: allowed-client}}
    spec:
      containers:
      - name: pod
        image: busybox:1.36
        command: ["sh", "-c", "sleep 3600"]
''')
    for dep, ns in (("api", "ckab-net"), ("blocked-client", "ckab-net"),
                    ("allowed-client", "ckab-client")):
        wait_rollout(dep, ns)

    log("CKA B starting state ready (17 exercises)")
    print("SEED_CKAB_OK")


if __name__ == "__main__":
    main()
    Path("/opt/k8s-learning-lab/active-lab").write_text("ckab\n")
