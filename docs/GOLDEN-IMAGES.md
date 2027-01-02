# Golden images — fast rebuilds on every platform

First-boot provisioning (kubeadm, worker images, CKS tooling, XFCE) takes
**15–25 minutes**. Once it succeeds, each platform saves a **golden image** of
the provisioned VM. Later rebuilds (`./lab.sh recreate <lab>` or a normal `up`
after a destroy) boot that image and skip provisioning — normally **1–3
minutes**, just enough to reseed the requested track.

## Commands

```bash
./lab.sh image status          # is a golden saved? k8sVersion, commit, timestamp
./lab.sh image save            # snapshot the current provisioned VM now
./lab.sh image delete          # drop it (the next build will provision from scratch)
./lab.sh recreate ckad         # destroy + rebuild, using the golden image if present
./lab.sh recreate ckad --fresh # discard the golden image and provision from scratch
```

Saving is automatic after the first successful provisioning (set
`K8S_LAB_AUTOSAVE=0` to disable). `image save` stops the VM briefly while the
disk is copied and starts it again.

`image status` prints something like:

```
Golden image: available
platform: kvm
k8sVersion: v1.37.4
commit: 1df1171
createdAt: 1798670451428
```

## Where the image lives and how it is restored

| Platform | Golden storage | Restore |
|---|---|---|
| **lima** (macOS) | `~/.local/share/k8s-learning-labs/lima-golden/disk` + `golden.json` (outside `~/.lima`, because `limactl delete` removes the instance directory) | after `limactl create`, the golden disk is copied over the fresh `~/.lima/<name>/disk` before the first start (`cp -c` APFS clonefile, fast and copy-on-write) |
| **kvm** (Linux desktop) | libvirt volume `k8s-learning-lab-golden.qcow2` in pool `default` + `~/.local/share/k8s-learning-labs/kvm/golden.json` | the new 50 GiB overlay is created with the golden volume as its read-only `--backing-vol` instead of the Ubuntu base image |
| **openshift** (KubeVirt) | DataVolume **`k8s-learning-lab-golden`** (a CDI clone of the VM PVC) + annotations | when the VM Template is processed, the DataVolume template source is switched from the ubuntu DataSource to `source.pvc: k8s-learning-lab-golden` |

The Linux/KVM golden also records the guest **MAC address** and the libvirt
**DHCP reservation** (the backend adds a `host` entry in the `default` network
and reuses the MAC on restore).  This keeps the guest IP identical to the one
embedded in the kubeadm API-server certificate SANs. On Lima the guest network
is fixed by the Lima configuration (shared SSH key in `~/.lima/_config/user`),
and on OpenShift the guest pod network keeps its address across restarts.

## What the golden contains

A complete disk snapshot of the lab VM: the Kubernetes cluster (etcd,
kubeadm certificates, kubeconfigs), Docker and containerd images (incl. the
`cka-worker` images and prewarmed workload images), course assets under
`/course` and `/opt/course`, the XFCE desktop, the preloaded
`calvarado2004/trivy-scan-k8s` ImagePolicyWebhook scanner image with a warmed
Trivy vulnerability and layer cache (see below), and the seeded CKAD starting
state that `provision.sh` applies at its end.  The exam timer/scorecards are
*not* in the VM — they live in the host `.state/` (or the OpenShift state PVC)
as before.  Switching tracks after a restore still runs the normal seed path.

### CKS B image-policy scanner

`setup/cks-install.sh` pulls the real
`calvarado2004/trivy-scan-k8s@sha256:c26d2e238ec4d84b91b09e5e6098373e47db66a5e89e49c0ce0d00a4e35bc27c`
image into Docker during first-boot provisioning. The published image is
amd64-only, so on arm64 hosts (Apple silicon) the script installs
`qemu-user-static` + binfmt support and runs the image with
`--platform linux/amd64`. The scanner unit's `ExecStartPre` guard
(`/usr/local/sbin/cksb-binfmt-guard.sh`) re-registers `qemu-x86_64` through
`systemd-binfmt` when the registration is missing after a reboot (some arm64
boots finish `systemd-binfmt` before the qemu registration is usable). It then
starts the scanner once in a temporary
container and asks it to scan `nginx:1.14.2`, `busybox:1.36` and
`nginx:1.30.9`, which populates `trivy`'s database and layer cache under
`/opt/k8s-learning-lab/cksb/scanner-cache`. The cache is mounted into the
`cksb-trivy-scanner.service` container (port `127.0.0.1:18080`), which runs
with `TRIVY_SKIP_DB_UPDATE=true` so CKS B scans are fast, offline and
deterministic. Rebuild the golden image (`./lab.sh recreate cksb --fresh`)
to refresh the preloaded vulnerability database; the scanner itself is not
started or stopped by lab switches. The CKS B seed warms the cache and
checks `/healthz` before applying its starting state.

## Invalidation and Kubernetes upgrades

The metadata records the Kubernetes version and (Lima/KVM) the repository
commit the golden was built from.  Changing code does not automatically throw
the image away — a working cluster should keep booting — so you decide:

```bash
./lab.sh image delete               # next recreate does a full provisioning
./lab.sh recreate ckad --fresh      # same, in one command
./lab.sh image status               # compare k8sVersion / commit with the repo
```

For a new Kubernetes version see [K8S-UPGRADE.md](K8S-UPGRADE.md): the
recommended route is to bump the pins and rebuild the golden once
(`recreate --fresh`), after which all later rebuilds are fast again.

## Is the VM stopped while the image is copied?

No — the VM is stopped for `image save`, so the disk snapshot is consistent.
On KVM the golden is taken right after provisioning while the cluster is
seeded and healthy; on OpenShift the VM is stopped (`virtctl stop`), the CDI
clone must reach `Succeeded`, and the VM is started again.

## Sensitive data

A golden image is a copy of the entire VM disk — SSH keys, kubeadm
certificates, kubeconfig credentials.  It stays in your own libvirt pool and
home directory; treat it as sensitive and remove it with `./lab.sh image
delete` if you no longer need it.

## Verification status

- **Lima (macOS)**: tested end to end — autosave after `lab.sh up`, then
  `./lab.sh recreate ckad --yes` from the golden in **1m0s** (the same command
  took 10m41s when the golden was missing). Health `ready`, 3/3 nodes; the
  node AGE (5h52m) showed it was the saved cluster, not a fresh provision.
- **KVM (Linux laptop)**: tested end to end — autosave after `lab.sh up`
  (golden `k8s-learning-lab-golden.qcow2`, recorded MAC + IP 192.168.124.55),
  then `./lab.sh recreate ckad --yes` in **4m01s** with the same IP and health
  ready 3/3 (~17 min from cloud image).
- **OpenShift (KubeVirt)**: the DataVolume-clone path is implemented and
  unit-tested (golden metadata, template DataVolume source rewrite); live
  cluster verification is still pending. See
  [VERIFICATION.md](VERIFICATION.md).

One real-run bug found and fixed: `limactl delete` removes the whole instance
directory, so an early design that kept `disk.golden` inside
`~/.lima/<name>/` lost the golden on recreate. The Lima golden now lives in
`~/.local/share/k8s-learning-labs/lima-golden/` (override
`K8S_LAB_LIMA_GOLDEN_DIR`).
