# Linux desktop: local KVM VM with libvirt

On a Linux workstation `lab.sh` uses the **KVM** platform: a normal local
KVM/QEMU virtual machine managed by libvirt (`qemu:///system`), with the web UI
on `127.0.0.1:8877` and the real XFCE desktop on the existing
`127.0.0.1:16082` noVNC tunnel — the same day-to-day experience as the macOS
Lima path. The other two support paths are **Lima on macOS** and
**OpenShift Virtualization** ([docs/OPENSHIFT.md](OPENSHIFT.md)).

```
host Linux desktop                              libvirt/KVM guest (Ubuntu 24.04)
  ./lab.sh up  ─┬─ FastAPI/uvicorn :8877              k8s-learning-lab
                ├─ virsh / libvirt qemu:///system     ├─ kubeadm control plane
                ├─ ssh -L 127.0.0.1:16082:6080        ├─ worker containers 1/2/staged
                └─ tools/kvm_vm.py                    ├─ Calico/Cilium, ingress-nginx, …
                                                      └─ XFCE + TigerVNC → noVNC :6080
```

![Linux KVM launcher](linux-kvm-launcher.png)

![Simulator with the live XFCE desktop in the KVM guest](linux-kvm-simulator.png)

## Prerequisites

Fedora (tested on Fedora 45):

```bash
sudo dnf install libvirt-daemon-kvm libvirt-client qemu-kvm \
                 cloud-utils-cloud-localds genisoimage
sudo systemctl enable --now libvirtd      # or rely on socket activation
sudo usermod -aG libvirt "$USER"          # re-login afterwards
```

Debian/Ubuntu (package names):

```bash
sudo apt install libvirt-clients libvirt-daemon-system qemu-system-x86 \
                 qemu-utils cloud-image-utils genisoimage
sudo usermod -aG libvirt "$USER"
```

The user must be able to talk to the **system** libvirt URI:

```bash
virsh -c qemu:///system uri        # qemu:///system
virsh -c qemu:///system list --all
```

The backend expects two existing libvirt objects (both standard on a desktop
with libvirt):

- storage pool **`default`** (usually `/var/lib/libvirt/images`);
- NAT network **`default`** (e.g. `192.168.122.0/24`; this host uses
  `192.168.124.0/24`). Do not share it with other lab networks.

If they are missing:

```bash
virsh -c qemu:///system pool-define-as default dir --target /var/lib/libvirt/images
virsh -c qemu:///system pool-start default && virsh -c qemu:///system pool-autostart default
virsh -c qemu:///system net-define /usr/share/libvirt/networks/default.xml
virsh -c qemu:///system net-start default && virsh -c qemu:///system net-autostart default
```

Only the libvirt API is used — no shelling out to `sudo` is required when the
user is in the `libvirt` group, and the VM disk volumes are created through the
storage pool rather than by writing to `/var/lib/libvirt/images` directly.

## Start

```bash
git clone https://github.com/calvarado2004/k8s-learning-labs.git
cd k8s-learning-labs
./lab.sh up
```

The first `up` downloads the Ubuntu 24.04 amd64 cloud image (~600 MB, cached as
a libvirt volume), builds the NoCloud seed ISO, defines and starts the VM,
copies this checkout into the guest at `/lab`, and runs `setup/provision.sh`
(Kubernetes v1.37.4, Calico, ingress-nginx, workers, CKS tools, XFCE). This
first boot takes roughly 15–25 minutes (the same provisioning as Lima).

Platform selection: on Linux `lab.sh` uses the **OpenShift** path if `oc` can
see the `k8s-learning-lab` Route, otherwise it uses **kvm**; on macOS it uses
`lima`. Force one with `K8S_LAB_PLATFORM=kvm|openshift|lima`. Inside the
OpenShift pod the Deployment sets `K8S_LAB_PLATFORM=openshift`.

The same lifecycle commands work as on macOS:

| Command | KVM behaviour |
|---|---|
| `./lab.sh up` | create/start the VM, sync `/lab`, provision, start the web UI + noVNC tunnel |
| `./lab.sh down` | stop web + tunnel, then `virsh shutdown` the VM (disk/cluster/progress kept) |
| `./lab.sh status` | libvirt state, web UI, health, Kubernetes version |
| `./lab.sh ssh` | `ssh candidate@<vm-ip>` (key `~/.local/share/k8s-learning-labs/kvm/id_ed25519`) |
| `switch`, `reset`, `check` | same web API as Lima/OpenShift |
| `recreate <lab>` | destroy the VM, recreate it from the **golden image** if present (fast), reseed; `--fresh` ignores/deletes the golden and provisions from the Ubuntu cloud image |
| `image status\|save\|delete` | show / snapshot / drop the provisioned golden image (`<vm>-golden.qcow2`) |
| `destroy` | undefine the domain and delete the overlay disk + seed ISO (golden image kept) |
| `web …`, `logs` | local uvicorn process, same as Lima |

## What the backend does

`app/backends.py` → `KvmBackend`, driven by `tools/kvm_vm.py` (used by
`lab.sh`):

| Piece | Value |
|---|---|
| libvirt domain | `k8s-learning-lab`, URI `qemu:///system`, machine q35, 4 vCPU, 8 GiB, host CPU passthrough |
| base volume | `<vm>-base.qcow2` in pool `default` — the pristine Ubuntu cloud image (kept as a cache) |
| root disk | `<vm>.qcow2` — 50 GiB qcow2 overlay backing onto the base volume (or the golden volume after a golden restore) |
| golden image | `<vm>-golden.qcow2` — a clone of the provisioned disk, created after the first provisioning and used as the overlay backing on rebuilds; metadata (MAC/IP/k8sVersion) in `~/.local/share/k8s-learning-labs/kvm/golden.json` |
| seed | `<vm>-seed.iso` — made with `cloud-localds`: `candidate` user, passwordless sudo, the VM SSH public key, hostname `labs-control` |
| network | libvirt network `default` (DHCP lease → IPv4 read with `virsh domifaddr --source lease`); a stable MAC + DHCP reservation in `golden.json` keeps the IP (and kubeadm cert SAN) on golden restores |
| guest access | `ssh -i ~/.local/share/k8s-learning-labs/kvm/id_ed25519 candidate@<ip>`; `sudo -n` for seeds/validators |
| repository | `tar | ssh` copies this checkout to `/lab` on every ensure (not a mount) |
| provisioning | `sudo -n bash /lab/setup/provision.sh` over SSH when `/opt/k8s-learning-lab/provisioned` is missing |
| desktop | existing noVNC inside the VM; `ssh -N -L 127.0.0.1:16082:127.0.0.1:6080` tunnel like Lima |

The VM is a normal libvirt domain: `virsh -c qemu:///system list`,
`virsh -c qemu:///system console k8s-learning-lab` (serial console),
`virsh -c qemu:///system dominfo k8s-learning-lab`, `virsh … dumpxml` all work.
There is no VNC graphics device configured — the desktop is the XFCE/noVNC
session inside the guest, reached through the SSH tunnel.

## Configuration

| Environment variable | Default | Meaning |
|---|---|---|
| `K8S_LAB_PLATFORM` | auto (`lima`/`kvm`/`openshift`) | force the backend |
| `K8S_LAB_LIBVIRT_URI` | `qemu:///system` | libvirt connection URI |
| `K8S_LAB_KVM_POOL` | `default` | storage pool for the three volumes |
| `K8S_LAB_KVM_NETWORK` | `default` | libvirt network for the guest NIC |
| `K8S_LAB_KVM_DIR` | `~/.local/share/k8s-learning-labs/kvm` | host SSH key, cloud-init files, domain XML, image download cache |
| `K8S_LAB_KVM_IMAGE` | Ubuntu 24.04 amd64 cloud image (noble, 20261213) | cloud image URL |
| `K8S_LAB_KVM_CPUS` / `K8S_LAB_KVM_MEMORY_MIB` / `K8S_LAB_KVM_DISK_GIB` | 4 / 8192 / 50 | VM shape (applies when the domain is defined) |
| `K8S_LAB_KVM_TIMEOUT` | 1800 | `lab.sh up` wait budget in seconds |
| `K8S_LAB_KVM_MAC` | `52:54:00:6b:38:4c` (first fresh create) | MAC used when no golden image has recorded one yet |
| `K8S_LAB_AUTOSAVE` | `1` | set `0` to skip automatically saving the golden image |

## Destroy / rebuild

`./lab.sh destroy` → `virsh undefine k8s-learning-lab` plus `vol-delete` of the
root overlay and seed ISO. The base cloud image volume and the downloaded image
cache are kept so the next `up` is fast. The golden volume is also kept, so
`./lab.sh recreate ckad` recreates the VM **from the golden image** in a few
minutes and reseeds CKAD; `./lab.sh recreate ckad --fresh` (or
`./lab.sh image delete`) forces a full reprovision from the cloud image.
See [GOLDEN-IMAGES.md](GOLDEN-IMAGES.md).

## Troubleshooting

- `virsh` without `-c qemu:///system` uses the *session* URI (`qemu:///session`)
  on a non-root user and shows no domains. Always use the system URI, as
  `lab.sh` does.
- `./lab.sh status` → `VM: k8s-learning-lab (running|stopped|absent)`.
- `virsh -c qemu:///system console k8s-learning-lab` for the serial console (Ctrl-] to exit).
- `/var/log/cloud-init-output.log` and `/var/log/cloud-init.log` in the guest
  show cloud-init/seed problems; `/var/log/k8s-learning-lab-provision.log` shows
  provisioning; `./lab.sh logs` shows the host web server.
- No DHCP lease: check `virsh -c qemu:///system net-info default` is active and
  the VM has an interface on it (`virsh domifaddr k8s-learning-lab`).
- No SSH: wait for cloud-init; the `candidate` key in cloud-init is
  `~/.local/share/k8s-learning-labs/kvm/id_ed25519.pub`.
- `virsh vol-list default | grep k8s-learning-lab` lists the three volumes.
- Provisioning failures are retried by re-running `./lab.sh up`; the VM keeps
  its disk and the marker `/opt/k8s-learning-lab/provisioned`.

## Verification

See [docs/VERIFICATION.md](VERIFICATION.md) for the exact Linux laptop run
(Fedora 45, libvirt 12.6, QEMU 11.1): VM create → cloud-init → provision →
3 Ready nodes, `check-all`, a solved exercise, stop/start, and track switch.


## Golden image

After the first successful provisioning the KVM backend saves
`k8s-learning-lab-golden.qcow2` (plus `golden.json` with the MAC/IP/Kubernetes
version) and `lab.sh` calls `./tools/lab_image.py autosave`. Later
`./lab.sh recreate <lab>` builds the overlay on that golden volume and reuses
the recorded MAC/DHCP reservation, so the cluster boots already provisioned
with its previous IP — typically in ~4 minutes instead of ~17. `./lab.sh image
status|save|delete` manage it; `recreate --fresh` discards it and reprovisions.
Full details: [GOLDEN-IMAGES.md](GOLDEN-IMAGES.md).
