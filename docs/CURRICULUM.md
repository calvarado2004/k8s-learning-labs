# Curriculum blueprint

Original practice exercises from K8s Learning Labs, aligned with the public certification domains published by the Linux Foundation.
The source URLs and full topics are in [`data/blueprint.json`](../data/blueprint.json).
These are independent exercises: no exam capture, question text, asset or answer key from another provider is included.
Kubernetes target: **v1.37**. Time limit: **120 minutes**; 17 exercises per lab (CKAD A, CKAD B, CKA and CKS) — one point each.

## CKAD A — Certified Kubernetes Application Developer

Official source: https://training.linuxfoundation.org/certification/certified-kubernetes-application-developer-ckad/

| Domain | Weight | Exercises |
|---|---:|---|
| Application Design and Build | 20% | 1, 2, 3, 4, 5 |
| Application Deployment | 20% | 6, 7, 8, 9 |
| Application Observability and Maintenance | 15% | 10, 11 |
| Application Environment, Configuration and Security | 25% | 12, 13, 14, 15 |
| Services and Networking | 20% | 16, 17 |

| # | Exercise | Domain | Topics |
|---:|---|---|---|
| 01 | Ship the greeting image | Application Design and Build | container images, Deployment |
| 02 | Fix the inventory CronJob | Application Design and Build | CronJob, workload choice |
| 03 | Add a checkout log sidecar | Application Design and Build | sidecar, multi-container Pods, emptyDir |
| 04 | Generate a report with an initContainer | Application Design and Build | init containers, emptyDir |
| 05 | Bind a claim to a static volume | Application Design and Build | PersistentVolume, PersistentVolumeClaim, volumes |
| 06 | Roll the catalog forward safely | Application Deployment | Deployment, rolling updates |
| 07 | Cut over to the green release | Application Deployment | blue/green, Services, labels |
| 08 | Install the ledger Helm chart | Application Deployment | Helm |
| 09 | Repair and apply a Kustomize overlay | Application Deployment | Kustomize, API deprecations |
| 10 | Give edge-gateway health probes | Application Observability and Maintenance | probes, health checks |
| 11 | Find the retry code in the logs | Application Observability and Maintenance | container logs, kubectl logs |
| 12 | Configure Storefront from ConfigMap and Secret | Application Environment, Configuration and Security | ConfigMap, Secret, environment variables, volume mounts |
| 13 | Harden the billing Pod identity | Application Environment, Configuration and Security | ServiceAccount, SecurityContext, least privilege |
| 14 | Budget a reporting Deployment | Application Environment, Configuration and Security | requests and limits, ResourceQuota |
| 15 | Use a custom resource | Application Environment, Configuration and Security | CRD, custom resources |
| 16 | Publish the cafe through Ingress | Services and Networking | Ingress, Ingress controllers |
| 17 | Restrict traffic to the backend | Services and Networking | NetworkPolicy |

## CKAD B — Certified Kubernetes Application Developer

Official source: https://training.linuxfoundation.org/certification/certified-kubernetes-application-developer-ckad/

| Domain | Weight | Exercises |
|---|---:|---|
| Application Design and Build | 20% | 1, 2, 3, 4 |
| Application Deployment | 20% | 5, 6, 7 |
| Application Observability and Maintenance | 15% | 8, 9, 10 |
| Application Environment, Configuration and Security | 25% | 11, 12, 13, 14 |
| Services and Networking | 20% | 15, 16, 17 |

| # | Exercise | Domain | Topics |
|---:|---|---|---|
| 01 | Build the staged status image | Application Design and Build | container images, multi-stage builds, Deployment |
| 02 | Collect on every node with a DaemonSet | Application Design and Build | DaemonSet, workload choice, tolerations |
| 03 | Run the three-completion batch import | Application Design and Build | Job, completions, parallelism |
| 04 | Give the reader a memory-backed scratch volume | Application Design and Build | ephemeral volumes, emptyDir, volumes |
| 05 | Roll the payments release back | Application Deployment | Deployment, rollouts, rollback |
| 06 | Install the pulse chart with Helm overrides | Application Deployment | Helm, values, releases |
| 07 | Finish the cyan Kustomize overlay | Application Deployment | Kustomize, overlays, image transforms |
| 08 | Give the slow API a startup probe | Application Observability and Maintenance | probes, startupProbe, readinessProbe |
| 09 | Diagnose the pricing worker crash | Application Observability and Maintenance | debugging, container logs, events |
| 10 | Replace the retired CronJob API | Application Observability and Maintenance | API deprecations, CronJob |
| 11 | Load the notifier settings with envFrom | Application Environment, Configuration and Security | ConfigMap, Secrets, envFrom |
| 12 | Apply team defaults with a LimitRange | Application Environment, Configuration and Security | requests, limits, quotas, LimitRange |
| 13 | Let a ServiceAccount read Pods | Application Environment, Configuration and Security | ServiceAccounts, RBAC, authorization |
| 14 | Give the token client its Secret | Application Environment, Configuration and Security | Secrets, volumes, environment variables |
| 15 | Repair the report Service | Services and Networking | Service, selectors, endpoints, troubleshooting |
| 16 | Lock down outbound traffic with an egress policy | Services and Networking | NetworkPolicy, egress |
| 17 | Split the portal with path-based Ingress | Services and Networking | Ingress, path routing |

## CKA — Certified Kubernetes Administrator

Official source: https://training.linuxfoundation.org/certification/certified-kubernetes-administrator-cka/

| Domain | Weight | Exercises |
|---|---:|---|
| Storage | 10% | 9, 10 |
| Troubleshooting | 30% | 14, 15 |
| Workloads & Scheduling | 15% | 11, 12, 13 |
| Cluster Architecture, Installation & Configuration | 25% | 1, 2, 3, 4, 5, 6, 7, 8 |
| Services & Networking | 20% | 16, 17 |

| # | Exercise | Domain | Topics |
|---:|---|---|---|
| 01 | Delegate Pod inventory to a ServiceAccount | Cluster Architecture, Installation & Configuration | RBAC, serviceaccounts |
| 02 | Give a group read-only node visibility | Cluster Architecture, Installation & Configuration | RBAC, ClusterRole |
| 03 | Save an etcd snapshot | Cluster Architecture, Installation & Configuration | etcd, backup |
| 04 | Install the audit-board Helm chart | Cluster Architecture, Installation & Configuration | Helm |
| 05 | Apply the site-config overlay | Cluster Architecture, Installation & Configuration | Kustomize |
| 06 | Install a governance custom resource | Cluster Architecture, Installation & Configuration | CRD, custom resources |
| 07 | Plan a highly available kubeadm control plane | Cluster Architecture, Installation & Configuration | kubeadm, HA control plane |
| 08 | Report control-plane certificate expiry | Cluster Architecture, Installation & Configuration | cluster lifecycle, certificates |
| 09 | Mount a persistent library volume | Storage | PersistentVolume, PersistentVolumeClaim |
| 10 | Configure delayed binding with a StorageClass | Storage | StorageClass, volume binding |
| 11 | Roll payments back to a known good release | Workloads & Scheduling | Deployment, rollback |
| 12 | Autoscale the render workers | Workloads & Scheduling | HorizontalPodAutoscaler |
| 13 | Pin a cache Pod to a fast node | Workloads & Scheduling | node affinity, labels, scheduling |
| 14 | Repair checkout-worker from its logs | Troubleshooting | debugging, Deployment, ConfigMap |
| 15 | Repair payment service discovery | Troubleshooting | Services, endpoints, CoreDNS, debugging |
| 16 | Restrict the database to API traffic | Services & Networking | NetworkPolicy |
| 17 | Route traffic through the Gateway API | Services & Networking | Gateway API, HTTPRoute, Ingress traffic |

## CKS — Certified Kubernetes Security Specialist

Official source: https://training.linuxfoundation.org/certification/certified-kubernetes-security-specialist-cks/

| Domain | Weight | Exercises |
|---|---:|---|
| Cluster Setup | 15% | 1, 2, 3, 4 |
| Cluster Hardening | 15% | 5, 6, 7 |
| System Hardening | 10% | 8, 9 |
| Microservice Vulnerabilities | 20% | 10, 11, 12, 17 |
| Supply Chain Security | 20% | 13, 14 |
| Monitoring, Logging and Runtime Security | 20% | 15, 16 |

| # | Exercise | Domain | Topics |
|---:|---|---|---|
| 01 | Stop metadata egress on one port | Cluster Setup | CiliumNetworkPolicy, metadata endpoint |
| 02 | Terminate TLS at the Ingress | Cluster Setup | Ingress, TLS |
| 03 | Capture a CIS kube-bench report | Cluster Setup | CIS benchmark, kube-bench, kube-apiserver, kubelet |
| 04 | Verify downloaded binaries before trust | Cluster Setup | supply chain, checksums, binary verification |
| 05 | Scope a reporter to ConfigMaps only | Cluster Hardening | RBAC, least privilege |
| 06 | Stop auto-mounting service-account tokens | Cluster Hardening | ServiceAccount, token automount |
| 07 | Remove anonymous cluster-admin access | Cluster Hardening | RBAC, API server access, anonymous requests |
| 08 | Confine a Pod with AppArmor | System Hardening | AppArmor, kernel hardening |
| 09 | Seal a Pod with seccomp and a read-only root | System Hardening | seccomp, SecurityContext, immutable runtime |
| 10 | Enforce restricted Pod Security in a namespace | Microservice Vulnerabilities | Pod Security Standards, Pod Security Admission |
| 11 | Run a Pod under the gVisor runtime | Microservice Vulnerabilities | RuntimeClass, sandboxed containers, gVisor |
| 12 | Rotate a Secret and make it immutable | Microservice Vulnerabilities | Secrets, workload configuration |
| 13 | Scan a container image with Trivy | Supply Chain Security | image scanning, Trivy, supply chain |
| 14 | Harden an insecure workload manifest | Supply Chain Security | static analysis, KubeLinter, workload hardening |
| 15 | Trace a Secret access in the audit log | Monitoring, Logging and Runtime Security | audit logs, access investigation |
| 16 | Write a Falco rule for shadow-file writes | Monitoring, Logging and Runtime Security | Falco, runtime detection |
| 17 | Deny privileged Pods through admission policy | Microservice Vulnerabilities | admission control, ValidatingAdmissionPolicy, privileged containers |
