# K8s Learning Labs

**102 original, hands-on Kubernetes exercises across six labs — CKAD A, CKAD B, CKA A, CKA B, CKS A and CKS B, 17 per lab — on one real local cluster.**

K8s Learning Labs is an exam-practice workstation with **three support paths: macOS (Lima), Linux desktop (KVM/libvirt) and OpenShift Virtualization (KubeVirt)**. Pick a track on the launcher, get a real Kubernetes **v1.37.4** environment, a real **XFCE** desktop in the VM (via noVNC), a live SSH terminal, and automated grading with **partial credit**.

> The questions, solutions, seed resources, validators and tests in this repository were authored for K8s Learning Labs. They are not copies of any exam provider's questions. The exercise domains are mapped to the publicly published Linux Foundation/CNCF certification competencies (see [Curriculum blueprint](docs/CURRICULUM.md)).

## Reference images

**Launcher — choose a track and open its exam room.**

![K8s Learning Labs launcher](docs/launcher.png)

**Simulator — CKS exercise pane with the embedded live XFCE desktop.**

![CKS simulator with embedded live XFCE desktop](docs/cks-simulator.png)

**Full-window real XFCE desktop inside the lab VM.**

![Full-window XFCE desktop](docs/xfce-desktop.png)

## Three support paths

| Platform | Lab VM | Web UI | Guide |
|---|---|---|---|
| **macOS** | Lima VM (Apple Virtualization) | host `http://127.0.0.1:8877` | this section |
| **Linux desktop** | KVM VM managed by libvirt (`qemu:///system`) | host `http://127.0.0.1:8877` | [Linux KVM desktop](docs/LINUX-KVM.md) |
| **OpenShift** | KubeVirt `VirtualMachine` created from an OpenShift Template | an OpenShift Route (HTTPS) | [OpenShift / KubeVirt](docs/OPENSHIFT.md) |

`lab.sh` picks the platform automatically: macOS → Lima; Linux → OpenShift when
`oc` can see the lab Route, otherwise the local KVM VM; in-cluster → OpenShift.
Set `K8S_LAB_PLATFORM=lima|kvm|openshift` to force one. All three share the same
FastAPI UI, validators, seeds and golden-image workflow.

## Start it (macOS / Lima)

Requirements: macOS on Apple silicon with Lima (the original local flow), a Linux desktop with KVM/libvirt (the native Linux flow), **or** an OpenShift cluster with OpenShift Virtualization and the `oc` CLI; Python 3.9+, plus Google Chrome only if you run the browser smoke tests. The checked-in `.tools/` and `.venv/` are local, gitignored helpers.

```bash
cd ~/k8s-learning-labs
./lab.sh up                       # create/boot VM, provision Kubernetes, seed CKAD, start web UI
open http://127.0.0.1:8877
```

The first `up` takes 15–25 minutes: it creates a 4 vCPU / 8 GiB / 50 GiB Ubuntu 24.04 VM (Lima here; KVM on Linux), installs Kubernetes v1.37.4, add-ons, the shared security tools, the XFCE desktop, then applies the CKAD starting state. A **golden image** is saved automatically afterwards, so later rebuilds skip this work (see below).

| Surface | URL / command |
|---|---|
| Launcher | <http://127.0.0.1:8877> |
| Simulator / live XFCE desktop | <http://127.0.0.1:8877/lab/ckad> (after choosing a track) |
| Full-window XFCE | <http://127.0.0.1:8877/desktop> |
| Host-only noVNC forward | `127.0.0.1:16082` → VM `127.0.0.1:6080` |
| VM | Lima `k8s-learning-lab`; repo mounted read-only at `/lab` |

`./lab.sh down` stops the web server and VM without deleting the disk, cluster or progress. `./lab.sh up` brings it back. `./lab.sh destroy` deletes the VM (confirmation required; `--yes` for scripts). `./lab.sh recreate cks` validates the manifest, rebuilds the VM and seeds that track from the golden image; add `--fresh` to discard the golden image and provision from scratch. `./lab.sh status` and `./lab.sh url` give quick answers; `./lab.sh help` lists every command.

## Golden images — fast rebuilds

After the first successful provisioning the platform saves a **golden image**
of the ready lab VM; later `./lab.sh recreate <lab>` rebuilds boot it and skip
the 15–25 minute provisioning (normally 1–3 minutes). Same workflow on all
three platforms (Lima disk copy, KVM qcow2 golden volume, OpenShift CDI
DataVolume clone).

```bash
./lab.sh image status            # is a golden saved? k8sVersion / commit
./lab.sh recreate ckad           # fast rebuild, uses the golden image
./lab.sh recreate ckad --fresh   # discard the golden image and reprovision
```

See [Golden images](docs/GOLDEN-IMAGES.md) and
[Kubernetes upgrades](docs/K8S-UPGRADE.md).

## Linux desktop with KVM (libvirt)

On a Linux workstation the local VM path uses a normal KVM virtual machine via
libvirt (`qemu:///system`) instead of Lima. The workflow is the same as on
macOS: one 4 vCPU / 8 GiB / 50 GiB Ubuntu 24.04 VM, the web UI on
`127.0.0.1:8877`, and the real XFCE desktop over the localhost noVNC tunnel.

```bash
# Fedora: libvirt-daemon-kvm libvirt-client qemu-kvm cloud-utils-cloud-localds genisoimage
# Debian/Ubuntu package names are in docs/LINUX-KVM.md
git clone https://github.com/calvarado2004/k8s-learning-labs.git
cd k8s-learning-labs
./lab.sh up
```

`lab.sh` on Linux uses the OpenShift path when `oc` can see the
`k8s-learning-lab` Route and otherwise uses the local KVM VM; macOS uses Lima.
Force a platform with `K8S_LAB_PLATFORM=lima|kvm|openshift`. The KVM backend
needs the libvirt `default` storage pool and `default` NAT network, plus the
user in the `libvirt` group. The first `up` downloads the Ubuntu cloud image,
creates the libvirt domain, copies this checkout to `/lab`, and runs the same
provisioning as Lima (15–25 min). See [Linux KVM desktop](docs/LINUX-KVM.md)
for prerequisites, the volume layout, configuration and troubleshooting.

## Linux on OpenShift Virtualization (KubeVirt)

On Linux the web UI runs in OpenShift and the lab VM is a KubeVirt
`VirtualMachine` created from the `k8s-learning-lab-vm` OpenShift Template
(Ubuntu cloud image, cloud-init bootstrap, SSH/noVNC Services, OpenShift Routes).

```bash
git clone https://github.com/calvarado2004/k8s-learning-labs.git
cd k8s-learning-labs
oc login ...                               # cluster access that can create a project
./deploy/openshift/deploy.sh               # RBAC, state PVC, image build, Deployment, Routes, VM Template
K8S_LAB_PLATFORM=openshift ./lab.sh up     # boots the KubeVirt VM and provisions CKAD (15-25 min first boot)
K8S_LAB_PLATFORM=openshift ./lab.sh url    # print the web Route URL
```

On Linux `lab.sh` chooses OpenShift automatically when `oc` can see the
`k8s-learning-lab` Route; otherwise it uses the local KVM VM. Set
`K8S_LAB_PLATFORM=openshift` to be explicit (the in-cluster web Deployment sets
it too; macOS uses `lima`). The same lifecycle commands work on every platform:
`up`, `down`, `status`, `switch`, `reset`, `check`, `ssh`, `recreate` and
`destroy`. VM start/stop uses `virtctl`; the VM is exposed with Kubernetes
Services and browser access goes through OpenShift Routes. See
[OpenShift / KubeVirt](docs/OPENSHIFT.md) for the architecture, Template
parameters, storage requirements and troubleshooting.

## What is inside

- **One shared cluster with mutually exclusive labs**: CKAD A, CKAD B, CKA A, CKA B, CKS A and CKS B each have their own neutral seed state. Switching labs resets the cluster and starts a fresh scorecard/timer. Only one lab is active at a time.
- **A real kernel and nodes**: control-plane node `labs-control`, joined worker containers `labs-worker-1` and `labs-worker-2`, and the staged node `labs-staged`. Kubelet, containerd, kubeadm, crictl, CoreDNS, Calico and Cilium all actually run.
- **Networking you can test**: ingress-nginx on NodePorts 30080/31080 and 31443, Gateway API + NGINX Gateway Fabric, CoreDNS, NetworkPolicy and CiliumNetworkPolicy enforcement.
- **Shared tooling**: Helm, metrics-server, Docker with a local registry (`registry.labs.local:5000`), Trivy, kube-bench, etcdctl, AppArmor, gVisor/runsc, Falco and Kubernetes audit logging.
- **Preloaded image-policy scanner (CKS B)**: the real `go-trivy-scanner` image and a warmed Trivy vulnerability cache are baked into the golden image. CKS B's ImagePolicyWebhook exercise configures kube-apiserver to reject an old image (`nginx:1.14.2`) using the running scanner and shows the rejection reason in Events.
- **A real XFCE 4.18 desktop** inside the VM: XFCE panel, File System and Home icons, Terminal, Lab Guide and Lab Notes (Mousepad). The simulator embeds this live desktop through noVNC and keeps a small **Lab Tools** dock for the browser SSH terminal, Field Guide, Solutions and Score.
- **Grading that explains itself**: every check names what passed/failed and why. A question passes only when every check passes, but a weighted partial score is shown for partly-correct work. The score summary totals earned / possible points.

## The 102 exercises

The curriculum is built from the official exam domains and weights (retrieved 2026-12-29):

- **CKAD** — Certified Kubernetes Application Developer: Application Design & Build, Application Deployment, Application Observability & Maintenance, Application Environment / Configuration / Security, Services & Networking. **CKAD A** is the original set; **CKAD B** is a second independent set.
- **CKA** — Certified Kubernetes Administrator: Storage, Troubleshooting, Workloads & Scheduling, Cluster Architecture / Installation / Configuration, Services & Networking. **CKA A** is the original set; **CKA B** is a second independent set.
- **CKS** — Certified Kubernetes Security Specialist: Cluster Setup, Cluster Hardening, System Hardening, Microservice Vulnerabilities, Supply Chain Security, Monitoring / Logging / Runtime Security. **CKS A** is the original set; **CKS B** is a second independent set.

Each lab has **17 original exercises**. The original CKAD, CKA and CKS sets are now CKAD A, CKA A and CKS A; the B sets are independent 17-exercise practice sets for the same certifications. Read the full domain mapping, official URLs and the full topic lists in [Curriculum blueprint](docs/CURRICULUM.md). The source-of-truth definitions live in [`tools/curriculum_ckad.py`](tools/curriculum_ckad.py), [`tools/curriculum_ckadb.py`](tools/curriculum_ckadb.py), [`tools/curriculum_cka.py`](tools/curriculum_cka.py), [`tools/curriculum_ckab.py`](tools/curriculum_ckab.py), [`tools/curriculum_cks.py`](tools/curriculum_cks.py), [`tools/curriculum_cksb.py`](tools/curriculum_cksb.py) and [`data/blueprint.json`](data/blueprint.json).

| Track | Sample original tasks |
|---|---|
| CKAD | build and ship a greeting image; fix a CronJob; add a log sidecar; generate a report with an initContainer; bind a static PV; rolling update; blue/green cutover; Helm; Kustomize + API deprecation; probes; log analysis; ConfigMap/Secret; ServiceAccount security; ResourceQuota; CRD; Ingress; NetworkPolicy |
| CKA | scoped Role/RoleBinding; group node visibility; etcd snapshot; Helm; Kustomize; CRD; kubeadm HA configuration; certificate-expiry report; static PV and delayed StorageClass binding; rollback; HPA; node affinity; repair a crash-looping worker; repair a broken Service; NetworkPolicy; Gateway API route |
| CKAD B | multi-stage image build; DaemonSet; Job completions; memory-backed emptyDir; rollout undo; Helm values; Kustomize overlay; probes; CrashLoop repair; CronJob API update; envFrom; LimitRange; ServiceAccount RBAC; Secret env + 0400 volume; Service repair; egress policy; path-based Ingress |
| CKA B | node-local PV; pending legacy claim; RoleBinding inspection; CSR kubeconfig; kubeadm join token; kubelet certificate rotation; Helm chart; ConfigMap key repair; Service selector repair; resource request repair; docs-site ConfigMap; pod anti-affinity; node taint/toleration; PriorityClass; CoreDNS hosts; NodePort; namespaceSelector NetworkPolicy |
| CKS B | default-deny egress; kubelet hardening; anonymous API access; RBAC scoping; resourceNames Secret access; read-only Deployment log volume; localhost seccomp; baseline Pod Security; encryption at rest; projected token audience; ingress NetworkPolicy; hardcoded-password removal; image digest pinning; VAP image allowlist; ImagePolicyWebhook + Trivy scanner; Falco shell rule; live audit-log investigation |
| CKS | Cilium metadata egress block; TLS Ingress; kube-bench report; binary checksum verification; least-privilege RBAC; ServiceAccount token mounting; anonymous cluster-admin removal; AppArmor; seccomp/read-only root; Pod Security Admission; gVisor; Secret rotation + immutability; Trivy image scan; static manifest hardening; audit-log investigation; Falco rule; ValidatingAdmissionPolicy |

Worked solutions are embedded in each scenario (the Simulator Solution window) and collected in [CKAD A solutions](docs/CKAD-SOLUTIONS.md), [CKAD B solutions](docs/CKAD-B-SOLUTIONS.md), [CKA A solutions](docs/CKA-SOLUTIONS.md), [CKA B solutions](docs/CKA-B-SOLUTIONS.md), [CKS A solutions](docs/CKS-SOLUTIONS.md) and [CKS B solutions](docs/CKS-B-SOLUTIONS.md). They show one valid approach; validators accept equivalent valid implementations where the task permits.

## Using the simulator

1. Choose a track on the launcher. The active card offers **Open** and **Stop**.
2. Read the question in the left pane. The right pane is the **real XFCE desktop** inside the VM; its **Terminal** icon opens `xfce4-terminal`.
3. Use **Lab Notes** (Mousepad) for your scratchpad; **Lab Guide** opens `/home/candidate/Lab-Guide.md`.
4. Press **Check answer** (`Ctrl`/`⌘` + `Enter`). Checks run inside the VM against live cluster state. Full pass = 1 point; a weighted partial value is recorded for partly-correct work.
5. **Lab Tools** dock below the desktop opens the browser SSH terminal, Field Guide, worked Solution and Score summary. **Exam Controls** has pause, check-all, finish and reset.

The timer is a study aid, not an enforced limit. **Finish exam** freezes it and shows the earned-point summary. **Stop** on the active lab card stops the VM and freezes the timer; **Start** boots it again without reseeding. Switching to another track reseeds the cluster for that track and resets its state.

## Grading and partial credit

Validators live in `app/validators.py` (CKAD), `app/cka_validators.py` (CKA) and `app/cks_validators.py` (CKS). Each validator:

- checks live state with `kubectl`, containers, files, HTTP or system tools;
- accepts reasonable alternative implementations (for example ConfigMap env vs `envFrom`, annotations vs the newer AppArmor field, equivalent label selectors);
- returns per-check `ok`, `name`, `detail` and `weight`, plus `passed`, `pointsEarned` and `maxPoints`;
- sets `passed` only when every check is true. A partial score is proportional to passed check weight, rounded to two decimals.

The API and UI support these fields (`result.pointsEarned`, `maxPoints`); the score summary displays earned/possible points and the full-pass count.

## Host commands

```bash
./lab.sh up
./lab.sh down
./lab.sh status
./lab.sh url
./lab.sh open
./lab.sh ssh
./lab.sh ssh 'kubectl get nodes'
./lab.sh switch cka
./lab.sh reset cka
./lab.sh check 12                 # validator JSON for active track
./lab.sh check all                # all 17 validators, concise summary
./lab.sh logs
./lab.sh recreate cks --yes          # rebuild from the golden image
./lab.sh recreate cks --fresh        # discard the golden and reprovision from zero
./lab.sh image status|save|delete    # golden image of the provisioned VM
./lab.sh web start|stop|restart|status|logs   # web only, via ./webui.sh too
```

On macOS and the Linux desktop the web UI is a FastAPI/uvicorn server on `127.0.0.1:8877`; `./webui.sh` starts/stops only the web layer, not the VM. On OpenShift it is a Deployment behind an HTTPS Route instead (see [OpenShift / KubeVirt](docs/OPENSHIFT.md)). On the local platforms the real XFCE desktop is reachable in the simulator, or standalone at `/desktop`; its noVNC port inside the VM is localhost-only and is exposed on the host only through a `lab.sh up` SSH tunnel on port 16082. Stop/Destroy closes that tunnel; Start reopens it. On OpenShift the desktop comes from the noVNC Route, relayed by the web pod's `/ws/novnc` endpoint.

## Testing

```bash
./lab.sh test quick               # isolated unit + integration suite; no VM or server required
./lab.sh test e2e                 # live API + launcher/simulator smokes + XFCE/noVNC check
RUN_ANSWER_KEYS=1 .venv/bin/pytest -q tests/e2e/test_answer_keys_e2e.py
RUN_E2E=1 RUN_REBUILD=1 .venv/bin/pytest -q tests/e2e/test_rebuild_e2e.py
```

See [Verification](docs/VERIFICATION.md) for the latest exact results. The **quick** suite is fast and hermetic. The **per-exercise answer-key test** switches to each track, verifies `check-all` finds zero fully-passing seeded exercises, solves each of the 17 individually with `tests/answers/<lab>-NN.sh`, asserts that validator then passes for exactly 1.0 point, and finishes with 17/17. Rebuild/UI-deploy E2E tests are optional and destructive. See [Testing](docs/TESTING.md) for details.

## Repository map

```
lab.sh, webui.sh              host lifecycle and web-only CLI (Bash, .sh extensions required)
app/server.py                  FastAPI API, state/timer, launch/stop/destroy transitions
app/backends.py                Lima (macOS), KVM (Linux desktop) and OpenShift/KubeVirt backends
tools/kvm_vm.py                CLI bridge for the libvirt/KVM VM used by lab.sh
app/validators.py              CKAD validators + shared kubectl/Checks helpers
app/cka_validators.py          CKA validators
app/cks_validators.py          CKS validators
app/static/                    launcher, simulator, real noVNC desktop view, xterm.js
setup/seed_ckad.py             CKAD reset/seed (original state for 17 exercises)
setup/seed_cka.py              CKA reset/seed
setup/seed_cks.py              CKS reset/seed
setup/seedlib.py               shared reset/kubectl helpers
setup/*-course/                the new CKAD/CKA/CKS course files
setup/provision.sh             first-boot VM provisioning
setup/xfce-install.sh, xfce/   XFCE desktop, Notes, icons, wallpaper, TigerVNC/noVNC
data/scenarios.json            CKAD A catalogue (17)
data/ckadb/scenarios.json      CKAD B catalogue (17)
data/cka/scenarios.json        CKA A catalogue (17)
data/ckab/scenarios.json       CKA B catalogue (17)
data/cks/scenarios.json        CKS A catalogue (17)
data/cksb/scenarios.json       CKS B catalogue (17)
data/blueprint.json            official domains/weights/topics snapshot
data/labs.json                 launcher definitions
tools/curriculum_*.py          authored source-of-truth for the 102 exercises
tools/build_curriculum.py      regenerates scenarios, blueprint, solution docs and answer scripts
tools/lab_iac.py               manifest validator
infra/labs/*.yaml              LabEnvironment manifests
deploy/openshift/              OpenShift: VM Template, Dockerfile/BuildConfig, RBAC, Deployment, Routes, deploy.sh
manifests/upstream/            community manifests + Gateway API CRDs (see third-party notices)
docs/ARCHITECTURE.md           deployment models, backends, lifecycle/state
docs/LINUX-KVM.md              Linux desktop KVM/libvirt VM: prerequisites, layout, operations
docs/GOLDEN-IMAGES.md           golden VM images for fast rebuilds (all three platforms)
docs/K8S-UPGRADE.md             how to bump the pinned Kubernetes version later
docs/OPENSHIFT.md              Linux/OpenShift Virtualization architecture and operations
docs/TESTING.md                test layers and commands · docs/VERIFICATION.md: recorded results
docs/CURRICULUM.md             exam domains, weights and topic lists · docs/*-SOLUTIONS.md: worked answers
docs/PROVENANCE.md             provenance/third-party notes · docs/ADDING_A_LAB.md: author a new lab
tests/                         quick unit/integration, browser smokes and opt-in live grading E2E
THIRD_PARTY_NOTICES.md         third-party license boundaries (font, xterm, upstream manifests)
LICENSE                        MIT for original project content
```

## State, resets and limitations

- `.state/exam.json` holds timer, flags and validator results; `.state/active-lab.txt` selects the track. `.state/setup.json` is the transient live build-progress payload.
- Each seed begins with a complete cleanup of practice namespaces, PVs, StorageClasses, RuntimeClasses, CRDs, practice RBAC objects and changed node labels, then copies its new course assets before building the starting state. Shared infrastructure (cluster, Gateway API, CNI, XFCE) survives resets.
- `Stop` preserves disk/cluster/score; `Destroy cluster…` wipes the VM and state (the golden image is kept — delete it with `./lab.sh image delete`). Redeploy validates the manifest and rebuilds from zero unless a golden image is present (then it restores the provisioned VM quickly; `recreate --fresh` forces a fresh provision). See [Architecture](docs/ARCHITECTURE.md) and [Golden images](docs/GOLDEN-IMAGES.md).
- These are independent study exercises, **not** a substitute for official training or an exam voucher. No real exam questions or answers are included.
- The project code/content is MIT-licensed; bundled third-party components remain under their own licenses — see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and [Provenance](docs/PROVENANCE.md).
