# Architecture

K8s Learning Labs is a single-user study platform with three support paths:
**Lima on macOS**, **KVM/libvirt on a Linux desktop**, and **OpenShift
Virtualization (KubeVirt)**. On the two local paths the host runs the FastAPI
UI and one disposable VM; every cluster, filesystem and desktop interaction
happens inside that VM. On OpenShift both the web UI and the VM are
cluster-native objects (see the OpenShift section below).

## Deployment model (macOS / Lima)

```
Mac browser (127.0.0.1:8877)
        │  FastAPI  ·  dynamic state  ·  exam validation API
        │  WebSocket → PTY/SSH (browser terminal)
        ▼
Lima VM "k8s-learning-lab"  (Ubuntu 24.04, 4 vCPU, 8 GiB, 50 GiB)
  ├─ kubeadm Kubernetes v1.37.4 control plane  labs-control
  ├─ worker containers  labs-worker-1, labs-worker-2, labs-staged
  ├─ Calico + Cilium chaining; ingress-nginx; Gateway API + NGINX Gateway Fabric
  ├─ Helm 3.22, metrics-server, Docker + registry.labs.local:5000
  ├─ CKS: Trivy, kube-bench, etcdctl, AppArmor, gVisor/runsc, Falco, audit log
  ├─ XFCE 4.18: TigerVNC :5901 → noVNC/websockify :6080 → host tunnel :16082
  └─ /lab read-only mount of this checkout
```

The host server listens on `127.0.0.1:8877` by default (`K8S_LAB_PORT`). The Lima instance is `k8s-learning-lab` (`K8S_LAB_VM`); its template mounts `~/k8s-learning-labs` at `/lab` and disables Lima's automatic port forwarding, so only deliberately exposed localhost ports exist. The noVNC tunnel is started by `./lab.sh up` and closed by `./lab.sh down` or the UI Stop/Destroy paths.

## OpenShift Virtualization platform (Linux)

`app/backends.py` hides the VM boundary behind three backends. `LimaBackend`
keeps the macOS flow (limactl shell, Lima SSH config, localhost noVNC tunnel);
`KvmBackend` is the Linux-desktop flow (see the next section).
`KubeVirtBackend` is selected automatically inside a pod
(`KUBERNETES_SERVICE_HOST` set) or with `K8S_LAB_PLATFORM=openshift` and uses
OpenShift-native objects:

| Concern | Implementation |
|---|---|
| Web UI | Deployment `k8s-learning-lab-web` + Service + Route `k8s-learning-lab` (edge TLS) |
| Exam state | PVC `k8s-learning-lab-state` mounted at `/opt/k8s-learning-labs/.state` |
| VM definition | OpenShift Template `k8s-learning-lab-vm` → Secret cloud-init, VirtualMachine, SSH/noVNC Services |
| VM console | Route `k8s-learning-lab-novnc` → Service `k8s-learning-lab-novnc` → noVNC on 6080 |
| VM lifecycle | `virtctl start|stop` with a kubeconfig generated from the pod service account; VM/Route state read with the Python Kubernetes client |
| Guest commands | SSH to Service `k8s-learning-lab-ssh` with the key in Secret `k8s-learning-lab-ssh` |
| Browser terminal | `/ws/terminal` → PTY → the same SSH command |
| Guest bootstrap | cloud-init creates `candidate` (NOPASSWD sudo), clones `/lab`, enables the `k8s-learning-lab-bootstrap` unit, runs `setup/provision.sh` |

The Template is posted to the `processedtemplates` OpenShift API and the
returned objects are created with the dynamic client. The noVNC URL is read from
the Route host by `GET /api/ui-config`, so the same static frontend works on
all three platforms. Because the OpenShift router closes an idle connection after
~30 s, long POST handlers (activate, stop, destroy, reset, check, check-all)
return a `StreamingResponse` that starts with a space and emits another space
every 10 s while a worker thread does the real work; whitespace is valid JSON
padding. The same router idle timeout cuts idle WebSockets, and noVNC sends
nothing while the desktop is static, so the noVNC page URL carries
`host=<web Route host>&path=ws/novnc`; the browser's RFB stream is relayed by
the web pod's `/ws/novnc` endpoint (`app/server.py`) to the noVNC Service, and
uvicorn's 20 s WebSocket pings keep the router tunnel alive. `docs/OPENSHIFT.md`
documents storage, Template parameters and troubleshooting.

## Linux desktop KVM platform

`app/backends.py::KvmBackend` (driven by `tools/kvm_vm.py` and `lab.sh`) is the
native Linux-desktop counterpart of the Lima backend:

- libvirt domain `k8s-learning-lab` on `qemu:///system` (q35, 4 vCPU, 8 GiB,
  host-passthrough CPU, virtio disk + NIC, serial console, no graphics device);
- libvirt storage pool `default`: `<vm>-base.qcow2` (Ubuntu 24.04 cloud image
  cache), `<vm>.qcow2` (50 GiB overlay) and `<vm>-seed.iso` (NoCloud seed
  generated with `cloud-localds`);
- libvirt network `default`: DHCP lease read with `virsh domifaddr --source
  lease`; SSH as `candidate` with a host-generated ed25519 key;
- the host checkout is copied to `/lab` with tar over SSH on every ensure (the
  Lima path mounts it at `/lab` instead);
- `sudo -n bash /lab/setup/provision.sh` runs over SSH on first boot; afterwards
  the same validators/seeds/terminal commands are used as on Lima;
- noVNC stay on `127.0.0.1:16082` via an SSH local forward identical to Lima.

`lab.sh` picks the platform with `K8S_LAB_PLATFORM`, or automatically: macOS →
`lima`, Linux → `openshift` when `oc` can see the lab Route, otherwise `kvm`;
inside an OpenShift pod `KUBERNETES_SERVICE_HOST` selects `openshift`.
`app/backends.py::platform_name()` / `make_backend()` implement the same
`lima` / `kvm` / `openshift` dispatch for the server. `docs/LINUX-KVM.md`
documents prerequisites, volumes, env vars and troubleshooting.

## Golden images

The first-boot provisioning takes 15–25 minutes. After it succeeds each backend
can save a **golden image** of the provisioned VM disk; later rebuilds boot it
and skip provisioning. `lab.sh` calls `tools/lab_image.py autosave` after a
successful provisioning, and also offers `image status|save|delete`;
`recreate <lab>` uses the golden when present and `--fresh` discards it.

| Backend | `save_golden()` | `create` with a golden |
|---|---|---|
| `LimaBackend` | stop instance, APFS-clone `~/.lima/<name>/disk` to `~/.local/share/k8s-learning-labs/lima-golden/disk` + `golden.json`, start again | after `limactl create`, copy the golden disk over the fresh instance disk before start |
| `KvmBackend` | stop VM, `virsh vol-clone` the overlay to `<vm>-golden.qcow2` in the storage pool, write `golden.json` with the guest MAC/IP, restart | create the new overlay with the golden volume as backing; reuse the MAC + DHCP reservation so the guest IP (and kubeadm cert SAN) stays valid |
| `KubeVirtBackend` | stop VM (`virtctl stop`), CDI-clone the VM PVC into DataVolume `<vm>-golden`, start again | rewrite the Template's DataVolume spec from the ubuntu DataSource to `source.pvc: <vm>-golden` |

Golden files live outside the disposable VM instance (`limactl delete` removes
the instance directory; libvirt pool volumes and the KubeVirt namespace
survive the VM delete).  Metadata records `k8sVersion`, a repo commit and a
creation timestamp.  Invalidating the image after a code/Kubernetes change is a
manual step (`lab.sh image delete` / `recreate --fresh`).  Docs:
[GOLDEN-IMAGES.md](GOLDEN-IMAGES.md), [K8S-UPGRADE.md](K8S-UPGRADE.md).

## Components

| Layer | Where | Responsibility |
|---|---|---|
| Host CLI | `lab.sh` | up/down, switch/reset, check, SSH, stop, destroy/recreate, noVNC tunnel |
| Web-only CLI | `webui.sh` | start/stop/restart/status/logs for the uvicorn web layer only |
| Host HTTP server | `app/server.py` | lab metadata, state/timer, validation, VM lifecycle, terminal WebSocket |
| Launcher | `app/static/home.*` | track cards, switch flow, Stop/Start, health and node list |
| Simulator | `app/static/index.html`, `app/static/js/app.js` | embedded XFCE desktop, question pane, hints, solutions, flags, points |
| Validators | `app/validators.py`, `app/cka_validators.py`, `app/cks_validators.py` | live checks; return weighted partial points and full-pass status |
| Seeds | `setup/seed_ckad.py`, `setup/seed_cka.py`, `setup/seed_cks.py`, `setup/seedlib.py` | reset practice state and build the 17-exercise starting state |
| Course assets | `setup/ckad-course/`, `setup/cka-course/`, `setup/cks-course/` | Dockerfile, Helm/Kustomize, CRDs, TLS material, config fixtures |
| Curriculum | `tools/curriculum_*.py`, `tools/build_curriculum.py`, `data/blueprint.json` | single source of truth; regenerates scenario JSON, docs and answer scripts |
| First-boot provisioning | `setup/provision.sh`, `setup/cka-install.sh`, `setup/cks-install.sh` | Kubernetes, CNI, add-ons, worker containers, CKS tools |
| XFCE installer | `setup/xfce-install.sh`, `setup/xfce/` | TigerVNC + noVNC, XFCE session, icons, Notes, wallpaper, xfconf |
| IaC | `infra/labs/*.yaml`, `tools/lab_iac.py` | per-track VM/Kubernetes/seed/scenario/validator contract |
| Tests | `tests/` | hermetic quick suite, browser smokes, per-exercise answer-key E2E |

## Kubernetes cluster

- **labs-control** — kubeadm control plane, Kubernetes v1.37.4, containerd.
- **labs-worker-1**, **labs-worker-2** — joined privileged systemd-container workers with their own kubelet/containerd/crictl/sshd.
- **labs-staged** — staged upgrade candidate (used by shared CKA infrastructure; not all authored exercises depend on it).
- **CNI**: Calico 3.33.1 with Cilium 1.20.6 in generic-veth chaining mode. Both Kubernetes NetworkPolicy and CiliumNetworkPolicy are enforced.
- **Add-ons**: ingress-nginx v1.15.1, Gateway API CRDs + NGINX Gateway Fabric 2.9.2, metrics-server, Helm, local Docker registry.
- **CKS tooling**: Trivy, kube-bench, etcdctl, AppArmor, gVisor/runsc in the worker runtimes, Falco, audit logging, and the metadata endpoints at `192.168.100.21:9055/9099`.
- **Course paths**: `/course` (CKAD/CKA) and `/opt/course` (CKS) are created fresh by each seed. `/lab` is the read-only checkout.
- Shared infrastructure such as the Gateway API, Cilium and worker nodes survives track switches; all practice namespaces and cluster-scoped exercise objects are reset.

## Seeding and grading

Each seed wrapper (`setup/seed-lab.sh`, `setup/cka-seed.sh`, `setup/cks-seed.sh`) executes the corresponding Python seed as root. The shared `seedlib.cleanup_learning_state()`:

1. unloads the AppArmor profile and deletes all non-platform namespaces (waiting for termination);
2. deletes PersistentVolumes, StorageClasses, RuntimeClasses, practice CRDs, the anonymous binding, admissions policies and the node label;
3. clears `/course` and `/opt/course`, recreates them with fresh course assets and resets Falco local rules;

Then the track-specific seed applies its starting resources, waits for critical rollouts, sets ingress NodePorts, and writes `/opt/k8s-learning-lab/active-lab`.

Validators run inside the VM as `python3 /lab/app/validators.py <n>` (likewise `cka_validators.py`, `cks_validators.py`). They emit one JSON object. Each check is `{ok, name, detail, weight}`. `passed` is true only when all checks are true; `pointsEarned` is proportional to passed weight and `maxPoints` is 1. The FastAPI route stores the full result and the UI shows explicit checks and partial points.

**Answer testing**: `tests/answers/<lab>-NN.sh` contains the reference answer for one exercise, generated from `tools/curriculum_<lab>.py`. `tests/e2e/test_answer_keys_e2e.py` verifies for each track: baseline check-all has 0/17 fully passing → each single exercise answer flips its own validator to passed/1.0 → final check-all is 17/17.

## Real XFCE desktop

The VM runs an actual XFCE 4.18 session, not a browser imitation:

- `tigervncserver@:1.service` starts Xtigervnc on `127.0.0.1:5901` with `SecurityTypes=None` and `localhost=yes`, running `xfce4-session`, `xfwm4`, `xfdesktop`, `xfce4-panel` as candidate.
- `k8s-learning-labs-novnc.service` runs `websockify --web=/usr/share/novnc 0.0.0.0:6080 127.0.0.1:5901` (all interfaces so the OpenShift Service can reach it; the HTTP server itself is still only reachable through the Route or the Lima tunnel).
- `lab.sh up` opens a host-only SSH forward `127.0.0.1:16082 → 127.0.0.1:6080`; the PID is in `.run/xfce-tunnel.pid`. `lab.sh down`, Stop and Destroy close it; `start_vm_and_wait()` runs `lab.sh up` and reopens it.
- The simulator reads the noVNC URL from `GET /api/ui-config`: `http://127.0.0.1:16082/vnc.html…` on Lima and KVM, or the OpenShift Route on KubeVirt. `/desktop` is a full-window wrapper. The Lab Tools dock below the desktop can still open the browser SSH terminal, Field Guide, Solutions and Score overlays.
- Desktop launchers: Terminal (`xfce4-terminal`), Lab Guide, Lab Notes (Mousepad on `/home/candidate/Lab-Notes.md`), plus XFCE's File System and Home icons. Theme: Greybird + elementary-XFCE; wallpaper set via xfconf; DPMS blanking disabled.
- `setup/xfce-install.sh` is idempotent and called at the end of `setup/provision.sh`, so from-scratch rebuilds include the desktop.

## Lifecycle and state

Host state:

- `.state/exam.json` — `startedAt`, `elapsedMs`, optional `runningSince`, `paused`, `finished`, `stopped`, `flagged`, per-question `results`.
- `.state/active-lab.txt` — selected track id.
- `.state/setup.json` — live first-boot / deploy progress (state, step, total, title, detail). Absent when idle.
- `.run/web.pid`, `.run/xfce-tunnel.pid` — local server and noVNC tunnel PIDs.
- Golden image metadata: `~/.local/share/k8s-learning-labs/lima-golden/golden.json` + `disk` (Lima), `~/.local/share/k8s-learning-labs/kvm/golden.json` + the libvirt volume `<vm>-golden.qcow2` (KVM), DataVolume `k8s-learning-lab-golden` annotations (OpenShift). See [GOLDEN-IMAGES.md](GOLDEN-IMAGES.md).
- On OpenShift the state directory is the 1 GiB PVC mounted at `/opt/k8s-learning-labs/.state`; the local PID/tunnel files are not used there.

Important routes:

- `GET /api/labs`, `GET /api/health` — catalogue, active lab, VM state, build progress, node health.
- `POST /api/labs/{id}/activate` — no-op if already active/running; boot+resume if same lab was stopped; boot+reseed if switching or missing.
- `POST /api/labs/{id}/stop` — active-only; freezes timer, stops VM, closes noVNC tunnel.
- `POST /api/labs/{id}/destroy` — deletes VM, clears score/timer, keeps launcher alive.
- `GET /api/labs/{id}/state`, `/scenarios`, `/exam/*` — timer/flags/questions.
- `POST /api/labs/{id}/check/{n}`, `/check-all`, `/reset` — validation and reseeding.
- `/desktop` — full-window live XFCE noVNC view.
- `/ws/terminal` — real PTY-backed SSH terminal used by the browser helper.

Stop does not reseed. Same-lab Start resumes timer state without reseed. Switching tracks or `Reset lab` reseeds. The transition lock avoids stale Stop/activate races.

## Reset boundaries and caveats

- A seed deletes all non-protected namespaces. It preserves: `default`, `kube-system`, `kube-public`, `kube-node-lease`, `ingress-nginx`, `nginx-gateway`, `cilium-secrets`, `metadata-access`.
- It removes PVs, StorageClasses, RuntimeClasses, the authored CRDs, practice cluster roles/bindings, admission policies and the `tier` node label. No global apiserver flags or CoreDNS configuration are changed by the authored exercises.
- Dedicated CKS tools and the audit log are installed at first boot and remain available across switches.
- The lab is intentionally single-VM/single-active-track. The IaC manifest still pins a VM shape per lab; running separate VMs per track would require multi-instance launcher changes (see `docs/ADDING_A_LAB.md`).
