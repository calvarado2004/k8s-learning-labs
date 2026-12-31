# Upgrading Kubernetes later

The lab is authored and validated for **Kubernetes v1.37.4** (see
[VERIFICATION.md](VERIFICATION.md)).  The version is deliberately pinned in
several version-specific places because the course uses exact apt package
versions, worker-image tags, and a staged older node for the CKA upgrade
exercise.  There is no single `K8S_VERSION` switch today.

## Where the version is pinned

| Place | Pins |
|---|---|
| `setup/provision.sh` | `K8S_VERSION=v1.37.4`, apt repo `.../core:/stable:/v1.37/deb/`, kubeadm images |
| `setup/cka-node/Dockerfile` | `KUBEADM_VERSION` / `KUBELET_VERSION` / `KUBECTL_VERSION` `1.37.4-1.1`, apt repos `v1.37` and `v1.36`, Docker apt repo |
| `setup/cka-install.sh` | builds `cka-worker:1.37.4` and `cka-worker:1.36.8` (the staged older node) |
| `setup/cka-nodes.sh` | worker node image tags (`cka-worker:1.37.4`, staged `1.36.8`) |
| `tools/curriculum_cka.py` | `clusterVersion: v1.37.4`, CKA07's kubeadm config, generated into `data/cka/scenarios.json`, `docs/CKA-SOLUTIONS.md`, answer scripts |
| `data/blueprint.json`, `tools/build_curriculum.py` | `kubernetesVersion: v1.37` (curriculum metadata) |
| `lab.sh`, README, docs | displayed version strings / help text |

Changing the Kubernetes version therefore means editing those pins, regenerating
the curriculum artefacts (`tools/build_curriculum.py`), and validating all 51
exercises again.

## Strategy A — rebuild a fresh golden (recommended)

The golden-image workflow makes the "clean rebuild" cheap, so the simplest and
safest route is:

1. Bump the pins above to the new version (and adjust the staged
   `cka-worker:1.36.8` node if the CKA upgrade question needs a different
   skew, plus the validators that mention it).
2. On each platform: `./lab.sh recreate ckad --fresh` (full provisioning with
   the new version, ~15–25 min). The new golden is saved automatically.
3. Validate: `./lab.sh check all`, the per-exercise answer-key E2E suite, then
   `./lab.sh image status` (it must show the new `k8sVersion`).
4. All later rebuilds on that platform are fast again.

Because the golden image embeds the whole cluster, the Kubernetes version is
effectively part of the image — `image delete` / `recreate --fresh` is the
invalidation switch.

## Strategy B — in-place kubeadm upgrade (not automated)

For a running lab VM the usual kubeadm flow is: back up etcd, review
`kubeadm upgrade plan`, upgrade the control plane (`kubeadm upgrade apply
v1.NEW`), upgrade kubelet/kubectl on the control plane and restart kubelet,
then upgrade the worker containers (rebuild the `cka-worker` images with the
new apt versions and `kubeadm upgrade node` inside them).  This path is not
wired into `lab.sh` today and needs care with the lab's privileged worker
containers and the intentionally old staged node.  It is also the kind of
activity one of the CKA exercises tests, so automated upgrades would collide
with the seeded exercise state.  Prefer Strategy A for the lab platform; use
Strategy B only as a manual study exercise.

## Making the version a single parameter (future work)

`setup/provision.sh` already has a `K8S_VERSION` variable, but the apt repo
channel and every version in the worker image build are hard-coded.  A clean
follow-up would add a `versions.env` (e.g. `K8S_MINOR=1.37`, `K8S_PATCH=1.37.4`,
`WORKER_OLD=1.36.8`) consumed by `provision.sh`, the Dockerfile build-args,
`cka-install.sh`, `cka-nodes.sh`, and the curriculum source, with
`lab.sh image status` showing the golden's version.  Until then use Strategy A
and the pin table above as the checklist.
