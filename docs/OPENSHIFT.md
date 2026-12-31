# Linux on OpenShift Virtualization (KubeVirt)

The OpenShift/KubeVirt support on `main` makes K8s Learning Labs run natively on Linux against a real
OpenShift cluster. The workstation no longer hosts a VM: the **FastAPI Web UI
runs as an OpenShift Deployment behind a Route**, and the **lab VM is a KubeVirt
`VirtualMachine`** created from an OpenShift **Template**.

```
                      OpenShift cluster (apps.ocp-think.levelg.io)
   browser  ──HTTPS──▶ Route k8s-learning-lab ─▶ Service ─▶ Pod k8s-learning-lab-web
     │                                                         │  (fastapi + virtctl)
     │  HTTPS (noVNC)                                          │
     └──────────────▶ Route k8s-learning-lab-novnc ─▶ Service k8s-learning-lab-novnc
                                                               │
                                     Kubernetes API (in-cluster service account)
                                                               │
                              VirtualMachine k8s-learning-lab ─┼─ PVC k8s-learning-lab
                                                               │   (30Gi Ubuntu clone)
                                Service k8s-learning-lab-ssh ──┘
                                                               │
                                                      virt-launcher pod
                                                       └─ Ubuntu VM: kubeadm control
                                                          plane + Docker worker nodes
```

![OpenShift launcher showing the live KubeVirt lab](openshift-launcher.png)

![Simulator with the real XFCE desktop embedded through the noVNC Route](openshift-simulator.png)

## Requirements

- OpenShift with OpenShift Virtualization (KubeVirt) and CDI installed.
- The `ubuntu` DataSource in `openshift-virtualization-os-images`.
- A StorageClass that allows CDI cloning and is writable by KubeVirt. The
  template defaults to `px-csi-repl2` (Portworx on the ThinkStation).
- `oc` logged in with permission to create a project and OpenShift objects.
- 4 vCPU / 8 GiB requested for the VM, plus a 30 GiB root disk.

## Deploy

```bash
git clone https://github.com/calvarado2004/k8s-learning-labs.git
cd k8s-learning-labs
./deploy/openshift/deploy.sh          # apply manifests + build the image with the BuildConfig
./lab.sh up                           # create the VM and provision the CKAD lab
./lab.sh url                          # https://k8s-learning-lab-<ns>.apps.<domain>
```

`deploy.sh` is idempotent. It creates the `k8s-learning-labs` project, a lab
SSH keypair in Secret `k8s-learning-lab-ssh` (only when missing), the RBAC
objects, the `k8s-learning-lab-state` PVC, the Binary BuildConfig and image,
the Deployment/Service and the two Routes, and it applies the OpenShift
Template `k8s-learning-lab-vm`.

On Linux `lab.sh` selects the `openshift` platform when `oc` can see the
`k8s-learning-lab` Route; otherwise it uses the local KVM desktop VM described
in [Linux KVM desktop](LINUX-KVM.md). macOS selects `lima`. Force one with
`K8S_LAB_PLATFORM=openshift|kvm|lima` (the in-cluster Deployment sets
`K8S_LAB_PLATFORM=openshift`).

| `lab.sh` command | On OpenShift |
|---|---|
| `up` | scales the web Deployment up, `POST /api/labs/<lab>/activate` (starts/creates the VM) |
| `down` | stops the KubeVirt VM, then scales the web Deployment to zero |
| `status` | shows the VM, the web Route, health and the active lab |
| `switch`, `reset`, `check [n|all]` | same web API calls as on Lima |
| `ssh [cmd]` | `oc exec` into the web pod, then SSH to the candidate account |
| `web start|stop|restart|status|logs` | scales/restarts the web Deployment, shows `oc logs` |
| `recreate <lab>` | destroys the VM, then activates that lab — recreates from the **golden DataVolume** if present (fast); `--fresh` deletes the golden |
| `image status\|save\|delete` | show / snapshot (CDI clone) / delete the golden DataVolume `k8s-learning-lab-golden` |
| `destroy` | deletes the VirtualMachine (the web UI, Template and golden DataVolume stay deployed) |

The first activation clones the Ubuntu DataVolume (usually under a minute) and
then boots the VM. `cloud-init` creates the `candidate` account, clones this
repository to `/lab`, and runs `setup/provision.sh` (Kubernetes v1.37.4,
Calico, ingress-nginx, worker containers, CKS tooling and XFCE/noVNC). That
first boot takes roughly 15–25 minutes. Progress:

```bash
oc get vm,dv,vmi,pvc -n k8s-learning-labs
oc logs deployment/k8s-learning-lab-web -n k8s-learning-labs
# inside the VM (via ./lab.sh ssh):
tail -f /var/log/k8s-learning-lab-bootstrap.log /var/log/k8s-learning-lab-provision.log
```

## The VM Template

`deploy/openshift/kubevirt-template.yaml` is an OpenShift `Template` named
`k8s-learning-lab-vm`. Processing it creates:

| Object | Item |
|---|---|
| Secret `<NAME>-cloudinit` | cloud-init user-data (candidate user, SSH key, bootstrap service) |
| VirtualMachine `<NAME>` | `runStrategy: Halted`, 4 cores, 8 GiB, virtio disk + cloud-init disk, masquerade NIC with ports 22 and 6080 |
| DataVolume `<NAME>` | clone of the `ubuntu` DataSource with an explicit `STORAGE_CLASS` |
| Service `<NAME>-ssh` | ClusterIP on 22, selecting the VM by `kubevirt.io/domain` |
| Service `<NAME>-novnc` | ClusterIP on 6080 for websockify |

Parameters:

| Parameter | Default | Required |
|---|---|---|
| `NAME` | `k8s-learning-lab` | yes |
| `NAMESPACE` | `k8s-learning-labs` | yes |
| `SSH_PUBKEY` | — | yes (the public key authorised for `candidate`) |
| `REPO_URL` | this GitHub repo | no |
| `REPO_BRANCH` | `main` | no |
| `STORAGE_CLASS` | `px-csi-repl2` | no |

Process it by hand (the web app does the same through the OpenShift API with
the key from Secret `k8s-learning-lab-ssh`):

```bash
oc process -n k8s-learning-labs -f deploy/openshift/kubevirt-template.yaml \
  -p SSH_PUBKEY="$(oc get secret k8s-learning-lab-ssh -n k8s-learning-labs \
       -o jsonpath='{.data.id_ed25519\.pub}' | base64 -d)" | oc apply -n k8s-learning-labs -f -

virtctl start k8s-learning-lab -n k8s-learning-labs
virtctl stop  k8s-learning-lab -n k8s-learning-labs
virtctl console k8s-learning-lab -n k8s-learning-labs
virtctl ssh candidate@vmi/k8s-learning-lab -n k8s-learning-labs --local-ssh
```

The web backend does not run `oc process` as a subprocess: it posts the
Template to the `processedtemplates` API and creates the returned objects with
the Kubernetes dynamic client. VM power operations use `virtctl start|stop`
with a kubeconfig generated from the pod's service-account token. VM state and
Route host are read with the Python Kubernetes client; the browser is told the
noVNC URL by `GET /api/ui-config`.

## How the web app reaches the VM

Inside the cluster (`KUBERNETES_SERVICE_HOST` set) the server selects the
KubeVirt backend. It then:

1. reads/creates the `VirtualMachine` (KubeVirt CRD) and starts it with
   `virtctl start`;
2. waits for SSH on Service `k8s-learning-lab-ssh.k8s-learning-labs.svc`
   using the key mounted from Secret `k8s-learning-lab-ssh` at
   `/etc/k8s-learning-lab/ssh/id_ed25519`;
3. runs validators and seeds over SSH (same commands as the Lima flow:
   `/usr/bin/python3 /lab/app/*_validators.py`, `sudo bash /lab/setup/... --reset`);
4. opens the browser terminal over the same SSH connection (`/ws/terminal`);
5. returns the noVNC Route URL for the embedded desktop.

Everything else (FastAPI routes, exam state, scenarios, scorecards) is shared
with the macOS/Lima platform. State lives in `.state/` mounted from the
`k8s-learning-lab-state` PVC mounted at `/opt/k8s-learning-labs/.state`.

## Storage note

Cloning the `ubuntu` DataSource into the DataSource's own StorageClass
(`portworx-rwx-kubevirt`) fails on the ThinkStation cluster with
`sharedv4 does not match (source: false, destination: true)`. An explicit
destination StorageClass (`px-csi-repl2`) clones in seconds, so the Template
sets `storageClassName: ${STORAGE_CLASS}`. On another cluster set the
`K8S_LAB_STORAGE_CLASS` environment variable on the web Deployment (or pass
`-p STORAGE_CLASS=...` to `oc process`) to a class that can clone the
DataSource.

## Security / limitations

- There is one shared lab VM per project and one active track at a time, as on
  the Lima workstation. Do not expose this deployment to multiple untrusted
  users.
- The web Route and the noVNC Route are protected only by TLS (edge
  termination). noVNC has no VNC password, matching the localhost-only Lima
  setup; restrict network access to the Routes (e.g. an OAuth proxy in front
  of the Service) before exposing this beyond a homelab.
- The VM needs nested container support (Docker is installed *inside* the VM).
  It works on the ThinkStation KubeVirt cluster because the guest kernel runs
  normally; gVisor exercises use the ptrace platform and do not need
  `/dev/kvm` in the guest.
- Removing the deployment is `oc delete project k8s-learning-labs`; this deletes
  the VM, its DataVolume/PVC, the Routes and the exam-state PVC.
- If provisioning inside the VM stalls on HTTPS downloads, check whether the
  Docker bridge MTU matches the VM NIC. The provision script derives the
  Docker MTU from the primary interface automatically (1400 on OVN-Kubernetes),
  so this should only matter for older images. `docker network inspect bridge`
  should show the same MTU as `ip link show` inside the VM.


## noVNC reconnects: the /ws/novnc relay

Symptom: the embedded desktop showed _Reconnecting_ every 30–60 seconds, even
with the desktop idle. The router access log was silent and TigerVNC logged a
clean client disconnect; in the browser the WebSocket closed with code **1006**
(abnormal closure, no close frame).

Root cause: an **idle WebSocket is dropped by the OpenShift router after ~30 s**.
noVNC sends no traffic while the XFCE screen is static (TigerVNC only sends
framebuffer updates on change). Reproduced with a raw RFB-over-WebSocket client
that disabled its WebSocket pings: the connection to the noVNC Route died at
30.2 s, while an identical connection straight to the VM Service stayed open
90 s. Setting the route's `haproxy.router.openshift.io/timeout-tunnel: 1h`
(present in `routes.yaml`) and even the cluster-wide
`IngressController.spec.tuningOptions.clientTimeout: 1h` did not stop it; the
latter was reverted, so the cluster router settings are back to defaults.

Fix: no longer point the iframe's RFB WebSocket at the router-facing noVNC
Route. `KubeVirtBackend.novnc_url()` appends
`&host=<web Route host>&path=ws/novnc` to the page URL (noVNC supports both
query parameters). The browser loads `vnc.html` from the noVNC Route as before,
but its WebSocket goes to the web pod's `/ws/novnc` endpoint, which relays the
RFB stream to `ws://k8s-learning-lab-novnc.<ns>.svc.cluster.local:6080`.
Uvicorn pings every connected WebSocket client every 20 s (the same mechanism
that keeps `/ws/terminal` alive), so the browser ↔ router leg is never idle; the
upstream leg uses the `websockets` library's own 20 s ping. Verified with a
Playwright idle session: **170 s connected, zero WebSocket closes**. The static
noVNC Route is still needed for `vnc.html` and the noVNC JavaScript assets.

If you override the URL with `K8S_LAB_NOVNC_URL`, include the `host` and `path`
parameters (or accept the reconnects); the default discovery builds them from
the two Routes. The relay needs the `websockets` Python package (added to
requirements and present via `uvicorn[standard]`) and only runs on the
`openshift` backend.


## Golden image

After the first successful provisioning the server stops the VM and CDI-clones
its DataVolume (`k8s-learning-lab`) into **`k8s-learning-lab-golden`**.  On a
later rebuild `create_vm()` rewrites the processed Template so the VM's
DataVolume template clones `source.pvc: k8s-learning-lab-golden` instead of the
ubuntu DataSource.  `./lab.sh image status|save|delete` manage it, autosave runs
after provisioning (`K8S_LAB_AUTOSAVE=0` disables), and `recreate --fresh`
discards the golden image.  See [GOLDEN-IMAGES.md](GOLDEN-IMAGES.md).

> Golden-image support on OpenShift is implemented and unit-tested; live
> cluster verification is still pending (see [VERIFICATION.md](VERIFICATION.md)).
