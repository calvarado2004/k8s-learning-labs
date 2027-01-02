# Verification record — 2026-12-29

> Cumulative record: the newest runs are at the end. As of the main merge
> (2026-12-30) the hermetic quick suite is `82 passed, 11 skipped`.

Environment: macOS arm64; Lima VM `k8s-learning-lab`; Ubuntu 24.04; Kubernetes v1.37.4; 3 Ready nodes (`labs-control`, `labs-worker-1`, `labs-worker-2`); web UI `127.0.0.1:8877`; noVNC `127.0.0.1:16082`.

## Quick, hermetic suite

```text
.venv/bin/python -m pytest -q
40 passed, 11 skipped in 0.45s
```

It covers catalogue integrity, 17 validator functions per track, manifest paths, all 68 per-exercise answer files, weighted partial-credit logic, the originality audit, timers/lifecycle APIs and UI invariants. No VM is touched.

## Live browser E2E

```text
RUN_E2E=1 .venv/bin/python -m pytest -q tests/e2e/test_live_e2e.py
6 passed in 76.86s
```

This runs launcher/UI smokes against the rebuilt VM, the real XFCE/noVNC check, and Stop→Start. `tests/ui_smoke.py` also exercises real keyboard input through the embedded desktop's dock terminal.

## Per-exercise grading (wrong → right)

The opt-in test switches to each track, resets it, checks the seeded baseline, solves eligible exercises individually using `tests/answers/<lab>-NN.sh`, checks after each, and finally calls check-all.

```text
RUN_ANSWER_KEYS=1 .venv/bin/pytest -q tests/e2e/test_answer_keys_e2e.py -k ckad
1 passed, 2 deselected in 147.70s

RUN_ANSWER_KEYS=1 .venv/bin/pytest -q tests/e2e/test_answer_keys_e2e.py -k 'cka and not ckad'
1 passed, 2 deselected in 223.57s

RUN_ANSWER_KEYS=1 .venv/bin/pytest -q tests/e2e/test_answer_keys_e2e.py -k cks
1 passed, 2 deselected in 137.82s
```

For every track the assertions were:

- seeded/wrong state: `check-all` has **17 results, 0 fully passing**, and `pointsEarned < pointsPossible`;
- each reference answer: its own validator then returns `passed: true`, `pointsEarned == maxPoints == 1`, with every check true;
- final `check-all`: **17/17 passed and 17 earned points**.

During the CKAD run, a deliberately wrong `/course/ckad/11/code.txt` produced a real partial result (`0 < pointsEarned < maxPoints`, passed false), then the correct reference answer earned 1.0. After solving CKAD12 normally, the test rewrote its env refs to the equivalent `envFrom` form and verified the validator still accepts it.

Additional live checks performed during development:

- CoreDNS on a worker originally looped and got pinned to `labs-control` in provisioning (`setup/coredns-learning.sh`).
- `registry.labs.local` is provided through CoreDNS and each worker's `/etc/hosts`; containerd has a `certs.d` HTTP-registry host config and `config_path` so Pods on workers can pull the authored image exercise.
- Gateway API validation probes all node InternalIPs because NGINX Gateway Fabric's default Service has `externalTrafficPolicy: Local`; it waits for the `edge-nginx` proxy Pod to be Ready.

## Originality / license audit

```text
.venv/bin/python tools/audit_originality.py
scenarios=68 unique_titles=51 official_domains=16 legacy_hits=0 answer_scripts=68
AUDIT OK: original catalogue, complete validators/answers, MIT and third-party notices, no legacy markers
```

Overlap comparison to the superseded catalogue before removal: **0 shared titles / 17** and **0 shared 8-word prompt windows** in all three tracks (see `docs/PROVENANCE.md`).

## Restore state after tests

Tests are destructive to score state. For a clean hand-off the active lab is reset to CKAD, `.state/exam.json` is removed, and the timer remains clean at 0:00 when the launcher is next opened. Use `./lab.sh switch <track>` to start a fresh attempt at any time.


## OpenShift Virtualization verification — 2026-12-30

Environment: Fedora 44 ThinkStation; OpenShift 4.22.22 (Kubernetes v1.35.9 host cluster) with OpenShift Virtualization (KubeVirt) 4.18.28; project `k8s-learning-labs`; web Route `https://k8s-learning-lab-k8s-learning-labs.apps.ocp-think.levelg.io`; noVNC Route `https://k8s-learning-lab-novnc-k8s-learning-labs.apps.ocp-think.levelg.io`; VM `k8s-learning-lab` (Ubuntu cloud image, 4 vCPU / 8 GiB / 30 GiB, StorageClass `px-csi-repl2`), 3 Ready nodes inside.

- `deploy/openshift/deploy.sh`: Binary BuildConfig built the image; Deployment rolled out 1/1; both Routes admitted; `/api/ui-config` returned `platform: openshift` and the noVNC Route URL.
- Activation created the VirtualMachine through the OpenShift `processedtemplates` API, the DataVolume clone reached Succeeded, the VMI was Running, cloud-init provisioning completed (3 Ready nodes), and `/api/health` reported `ready` with `v1.37.4` and 3/3 nodes.
- `POST /api/labs/ckad/reset` over the Route took 1m14s and returned valid JSON (streamed heartbeat kept the connection alive). `./lab.sh check all` took 32.9s and returned the expected seeded baseline: 0/17 fully passing, partial credit on several questions.
- `./lab.sh ssh 'bash /lab/tests/answers/ckad-01.sh'` then `./lab.sh check 1`: passed 1.0, 9/9 checks.
- `./lab.sh down` (36.5s): VM Stopped and web Deployment scaled to zero. `./lab.sh up` (1m19s): VM started, cluster settled, score and elapsed time preserved; Q1 still 1.0.
- `./lab.sh switch cka` (3m52s) seeded CKA and `./lab.sh check 1` returned the expected seeded result; `./lab.sh switch ckad` (1m14s) returned to CKAD.
- Playwright loaded the launcher and `/lab/ckad` over the HTTPS Route, the iframe switched to the noVNC Route, and the live XFCE desktop rendered and accepted pointer input.

Screenshots: `docs/openshift-launcher.png`, `docs/openshift-simulator.png`.

Linux fixes discovered on the real cluster: Docker's default 1500 bridge MTU stalls TLS on the KubeVirt 1400 pod network, so `setup/provision.sh` now sets the Docker MTU from the VM's primary interface; `setup/cks-install.sh` writes the kube-apiserver manifest temp file in the same directory (`/tmp` is tmpfs in the cloud image, `os.replace` returned EXDEV); Helm/Trivy/kube-bench/worker-image downloads select amd64 or arm64 from `uname -m`; cloud-init grants `candidate` passwordless sudo.


## noVNC idle-reconnect fix — 2026-12-30

- Reproduced the iframe reconnect: Playwright idle session showed a WebSocket close every 30–60 s; the browser reported close code **1006**. A raw RFB-over-WebSocket test with `ping_interval=None` to the noVNC Route closed at **30.2 s**, while the same connection directly to the `k8s-learning-lab-novnc` Service stayed open 90 s. Route `timeout-tunnel: 1h` and cluster `tuningOptions.clientTimeout: 1h` did not help (clientTimeout reverted to default).
- Fix: `/ws/novnc` relay in the web pod; `novnc_url()` adds `host=<web Route host>&path=ws/novnc`; uvicorn's 20 s pings keep the browser↔router tunnel alive.
- After the fix: Playwright idle session on `/lab/ckad` stayed **Connected for 170 s with zero WebSocket closes**; the desktop rendered and the existing Lab Terminal window was interactive; websockify saw only the web-pod relay source (10.130.2.x), not the router.
- Quick suite after the change: 63 passed, 11 skipped (including the new noVNC upstream-URL test).


## Linux KVM desktop verification — 2026-12-30

Environment: Fedora 45 laptop `carlos-lenovo` (22 cores, 93 GiB RAM); libvirt
12.6.0, QEMU 11.1.3, `qemu:///system`; libvirt storage pool `default`; libvirt
NAT network `default` (192.168.124.0/24); Ubuntu 24.04 cloud image; KVM domain
`k8s-learning-lab` (4 vCPU / 8 GiB / 50 GiB).

- `./lab.sh up` (first run): downloaded the Ubuntu cloud image into
  `k8s-learning-lab-base.qcow2`, created the 50 GiB overlay and NoCloud seed
  volume, defined/started the domain, cloud-init created `candidate` with SSH
  key + NOPASSWD sudo, copied the checkout to `/lab`, provisioned, and started
  the web UI (`http://127.0.0.1:8877`) plus the noVNC tunnel
  (`127.0.0.1:16082`). Result: v1.37.4, 3/3 nodes, active CKAD.
  First run took ~20 min of VM time (host suspend interrupted the long wait;
  the VM disk state survived and `./lab.sh up` continued).
- Real-run fix: `xfdesktop --reload` in `setup/xfce-install.sh` hung on this KVM
  guest (the last provisioning line). Bounded it with `timeout 15` and added
  an xfdesktop restart fallback; the next full recreate provisioned without
  stalling and xfdesktop was running.
- `./lab.sh check all`: seeded baseline **0/17**, partial credit on several
  questions (33.7 s). `./lab.sh ssh 'bash /lab/tests/answers/ckad-01.sh'` then
  `POST /api/labs/ckad/check/1` → passed **1.0, 9/9 checks**, scorecard
  `passed=1, earned=4.39`.
- `./lab.sh down` (40.5 s): VM shut off, web UI + tunnel stopped.
  `./lab.sh up` (45.4 s): VM restarted, health `ready v1.37.4 3/3`, the score
  (1 passed, 4.39) and timer preserved.
- `./lab.sh switch cka` (2m35s): CKA seeded, Q1 gave the expected seeded
  partial result. `./lab.sh switch ckad` (1m10s).
- `./lab.sh recreate ckad --yes`: destroy (graceful shutdown, `virsh undefine`,
  delete overlay + seed; base image kept) then a fresh cloud-init/provision
  cycle → exit 0, health ready 3/3, `check all` 0/17, xfdesktop running.
- Playwright (via SSH port-forward to the laptop): launcher and `/lab/ckad`
  rendered over the local UI, iframe noVNC connected to `127.0.0.1:16082`,
  live XFCE desktop with wallpaper/icons, `/api/ui-config` returned
  `platform: kvm`.
- Host: `virsh -c qemu:///system list --all` shows the domain;
  `virsh vol-list default | grep k8s-learning-lab` lists base, overlay, seed.

Screenshots: `docs/linux-kvm-launcher.png`, `docs/linux-kvm-simulator.png`.

- Laptop quick suite: `75 passed, 11 skipped` after adding `httpx` to
  `requirements-dev.txt` (Starlette TestClient needs it on a fresh venv).

## Main merge — three platforms on `main` + golden images (2026-12-30)

- Merged `linux-kubevirt` and `linux-desktop` into `main`: they were linear
  descendants of `main`, so this was a fast-forward to `5d7043d` plus the
  follow-up `e36092c` (default VM repo branch → `main`, branch-checkout
  instructions removed, docs unified). `origin/main` is at `e36092c`;
  both feature-branch tips are ancestors of `main`.
- Quick suite on `main`: **82 passed, 11 skipped** (includes the new
  `tests/unit/test_golden.py` golden-metadata/template-rewrite tests).
- **Lima golden image** (macOS): `lab.sh up` autosaved the golden after the
  VM was running (`image status`: `platform lima`, `k8sVersion v1.37.4`).
  `lab.sh recreate ckad --yes` with the golden → **1m0s** (the same command
  without a golden took 10m41s); health `ready v1.37.4 3/3`, and the node AGE
  (5h52m) showed it was the saved cluster. Bug found on the way: `limactl
  delete` removes `~/.lima/<name>`, so the golden is now kept in
  `~/.local/share/k8s-learning-labs/lima-golden/`.
- **KVM golden image** (Linux laptop): autosave after `lab.sh up` created
  `k8s-learning-lab-golden.qcow2` with recorded MAC `52:54:00:1b:85:ab` and
  IP `192.168.124.55` (DHCP reservation); `lab.sh recreate ckad --yes`
  restored it in **4m01s** (vs ~17 min fresh provision), same IP, health
  ready 3/3.
- **OpenShift golden image**: implemented (CDI DataVolume clone +
  `source.pvc` DataVolume-template rewrite) and unit-tested; live cluster
  verification pending (the ThinkStation deployment was left untouched
  after the earlier noVNC verification).
- Golden-image commands: `./lab.sh image status|save|delete`,
  `./lab.sh recreate <lab> [--fresh]`; see `docs/GOLDEN-IMAGES.md` and the
  Kubernetes-version notes in `docs/K8S-UPGRADE.md`.

## CKAD B — a new 17-exercise CKAD set (2026-12-31)

The original CKAD set is now presented as **CKAD A** (same lab id `ckad`).
**CKAD B** is a new, independent lab (`ckadb`) authored against the same
official CKAD domain map:

- Application Design and Build (4): multi-stage image build + Deployment,
  DaemonSet on every node, 3-completion Job, memory-backed emptyDir.
- Application Deployment (3): rollout undo, Helm chart install with value
  overrides, Kustomize overlay completion.
- Application Observability and Maintenance (3): startup/readiness probes,
  CrashLoopBackOff command repair, retired CronJob API fix.
- Application Environment, Configuration and Security (4): envFrom
  ConfigMap+Secret, LimitRange defaults, ServiceAccount RBAC, Secret as env +
  0400 volume.
- Services and Networking (3): broken Service repair, egress NetworkPolicy,
  path-based Ingress with rewrite-target.

New files: `tools/curriculum_ckadb.py`, `data/ckadb/scenarios.json`,
`setup/seed_ckadb.py`, `setup/ckadb-seed.sh`, `setup/ckadb-course/`,
`app/ckadb_validators.py`, `infra/labs/ckadb.yaml`, 17 generated
`tests/answers/ckadb-NN.sh`, `docs/CKAD-B-SOLUTIONS.md`.
Registrations: `data/labs.json` (4 labs), server `LAB_FILES` /
`VALIDATOR_PATHS` / `SEED_PATHS`, `lab.sh` target validation,
`tools/build_curriculum.py`, `tools/audit_originality.py` and the E2E lists.

Live verification (macOS Lima, Kubernetes v1.37.4):

- `./lab.sh switch ckadb` seeded in 1m41s; `./lab.sh check all` baseline
  **0/17** with partial weights only.
- `RUN_ANSWER_KEYS=1 pytest -q tests/e2e/test_answer_keys_e2e.py -k ckadb`
  → **1 passed in 165.55s**: starting from 0/17, each of the 17 reference
  answers flipped its validator to `passed: true`, `pointsEarned == 1`,
  and the final check-all reported 17/17 with 17 points.
- After the run `./lab.sh switch ckad` re-seeded CKAD A and its baseline was
  again 0/17.
- Hermetic suite: **84 passed, 12 skipped**; `lab_iac validate all` — 4 labs
  OK; originality audit: `scenarios=68 unique_titles=68`, answer_scripts=68.

Two live-run fixes during CKAD B authoring: the restart-count checks ignore
Pods with a deletionTimestamp (a terminating old CrashLoop pod was counted),
and the Ingress exercise specifies the nginx `rewrite-target: /` annotation
(Prefix passes the original `/support` path to the support nginx).


## CKA B — a second 17-exercise CKA set (2027-01-01)

The original CKA set is now **CKA A** (same lab id `cka`). **CKA B** (`ckab`)
is an independent set mapped to the public CKA domains: Storage 2 (node-local
PV, delayed legacy claim), Troubleshooting 4 (ledger ConfigMap key, inventory
Service, report-jobs request, docs-site ConfigMap), Workloads & Scheduling 3
(anti-affinity, taint/toleration, PriorityClass), Cluster Architecture 5
(RoleBinding inspection, CSR/kubeconfig, kubeadm join token, kubelet
certificate rotation, Helm clock chart) and Services & Networking 3 (CoreDNS
hosts, NodePort, namespaceSelector NetworkPolicy).

New files: `tools/curriculum_ckab.py`, `data/ckab/scenarios.json`,
`setup/seed_ckab.py`, `setup/ckab-seed.sh`, `setup/ckab-course/`,
`app/ckab_validators.py`, `infra/labs/ckab.yaml`, 17 generated answer scripts
and `docs/CKA-B-SOLUTIONS.md`. Registration follows the CKAD B pattern in
`data/labs.json`, `app/server.py`, `lab.sh`, build/audit tools and tests.

Live verification (macOS Lima, Kubernetes v1.37.4):

- `./lab.sh switch ckab` seeded successfully; baseline `check all` **0/17**.
- `RUN_ANSWER_KEYS=1 pytest -q tests/e2e/test_answer_keys_e2e.py -k ckab`
  → **1 passed in 176.35s**: each reference answer flips its validator to 1.0
  and the final check-all reports 17/17 with 17 points.
- Live-run fixes: create `/srv/ckab-archive` on `labs-worker-1` for the
  node-local PV; `kubectl auth can-i` output (`no`) no longer treated as an
  error; CSR cleaned globally and answer made idempotent; kubeconfig CA
  embedded with `--certificate-authority`+`--embed-certs`; ignore terminating
  Pods in the taint check; CoreDNS answer restarts the CoreDNS Deployment and
  waits for both replicas; NodePort probe tolerates kube-proxy programming
  time; the anti-affinity exercise precedes the worker-2 taint.

## CKS B — a second 17-exercise CKS set with live image-policy admission (2027-01-02)

The original CKS set is now **CKS A** (same lab id `cks`). **CKS B** (`cksb`)
is an independent set across the CKS domains: Cluster Setup 2 (default-deny
egress + DNS/API allow; kubelet hardening), Cluster Hardening 3 (anonymous
API auth, cluster-wide pod-deleter binding scoped to a namespace,
`resourceNames` Secret access), System Hardening 2 (read-only Deployment with
a writable log volume; localhost seccomp profile), Microservice Vulnerabilities
5 (baseline Pod Security, encryption at rest, projected audience token,
same-namespace ingress policy, hardcoded-password removal), Supply Chain
Security 3 (digest pinning, VAP image allowlist, ImagePolicyWebhook) and
Monitoring/Logging/Runtime 2 (Falco shell rule, live audit-log Secret lookup).

The Supply Chain **ImagePolicyWebhook** exercise follows
[the author's lab guide](https://calvarado04.com/image-policy-webhooks-on-kubernetes-image-scanner-admission-controller/)
and runs the real [go-trivy-scanner](https://github.com/calvarado2004/go-trivy-scanner)
image. A preloaded scanner service already listens on `127.0.0.1:18080`
(`ImageReview` `POST /scan`, policy: reject >3 CRITICAL). The candidate only
configures the Kubernetes side: `AdmissionConfiguration`, image-policy config,
scanner kubeconfig, enabling `ImagePolicyWebhook` and mounting
`/etc/kubernetes/admission-control` into kube-apiserver. The validator then
creates a Pod with `nginx:1.14.2` and expects a forbidden response containing
the scanner's `critical=31>3` reason; it also verifies the Deployment
`legacy-web` ReplicaSet event carries the same rejection, and that
`busybox:1.36` is still admitted. This was tested against the actual scanner
image (`calvarado2004/trivy-scan-k8s@sha256:c26d2e23…`), not a mock.

Golden image / scanner preload: `setup/cks-install.sh` now pulls that image,
installs `qemu-user-static`+binfmt on arm64, warms Trivy's vulnerability DB and
the three exercise images into `/opt/k8s-learning-lab/cksb/scanner-cache`, and
installs the `cksb-trivy-scanner.service` Docker unit. The scanner image and
cache are therefore part of the refreshed golden image (no pull or DB download
is needed when a candidate starts the exercise). It uses
`TRIVY_SKIP_DB_UPDATE=true` for deterministic offline scans. The scanner
service runs `/usr/local/sbin/cksb-binfmt-guard.sh` as `ExecStartPre`; it
re-registers `qemu-x86_64` if missing after an arm64 reboot, preventing the
`exec format error` loop seen during golden-image verification. `/opt/k8s-learning-lab/cks/`
also now keeps baseline copies of the kube-apiserver manifest and the
`labs-worker-1` kubelet config.

Live verification (macOS Lima arm64 with amd64 emulation, Kubernetes v1.37.4):

- `./lab.sh switch cksb` seeded in **1m10.6s** (including scanner warm checks),
  baseline `check all` **0/17** with partial weights only.
- `RUN_ANSWER_KEYS=1 pytest -q tests/e2e/test_answer_keys_e2e.py -k cksb`
  → **1 passed in 670.67s (11:10)**: all 17 reference answers flipped their
  validators to `passed: true` / 1.0, and the final check-all reported
  **17/17, 17 points**. The Q15 ImagePolicyWebhook checks passed against the
  live scanner (`nginx:1.14.2` rejected with `critical=31>3`;
  `busybox:1.36` admitted; denial visible in Events).
- Cleanup was verified by switching from the fully solved CKS B state to CKS A:
  the cluster came back healthy (3/3 Ready, etcd `readyz` OK, secrets readable,
  no CKS B apiserver flags). The cleanup first rewrites all Secrets back to
  plaintext using a temporary identity-first encryption config while the
  candidate's aescbc provider is still available, then restores the baseline
  kube-apiserver manifest and kubelet config. Without this, encrypted Secrets
  would become undecryptable once the provider was removed.
- Live-run fixes folded in: Q3 waits for `readyz` after the API server's
  bootstrap hooks; Q9 no longer depends on the `strings` binary; Q14 retries
  until the ValidatingAdmissionPolicy controller has synced; Q11 and Q1 retry
  NetworkPolicy propagation before declaring a connection open; cleanup restores
  both the API server and the worker kubelet.
- Final static checks: `lab_iac validate all` → **6 labs OK**;
  `tools/audit_originality.py` → `scenarios=102 unique_titles=102
  answer_scripts=102`; hermetic pytest → **88 passed, 14 skipped**.

The CKS B authoring pass also refreshed the golden image so future
`./lab.sh recreate cksb` runs include the scanner image/cache and systemd unit.
The refreshed golden (saved at commit `e3196ca`) was itself verified:

- after saving, the VM restart auto-started `cksb-trivy-scanner.service`, the
  `qemu-x86_64` binfmt registration was present and `/healthz` returned `ok`;
- `./lab.sh recreate cksb --yes` rebuilt the VM **from the golden image in
  2m51.3s**; the scanner was active, the pinned
  `calvarado2004/trivy-scan-k8s@sha256:c26d2e23…` image was present locally,
  the CKS B seed completed and baseline `check all` was **0/17**;
- on that golden-recreated VM, running only CKS B Q15's reference answer made
  the live ImagePolicyWebhook check pass **10/10** (`nginx:1.14.2` rejected
  with `Rejected: image vulnerability policy violated: [nginx:1.14.2
  (critical=31>3)]` and `busybox:1.36` admitted); `./lab.sh reset cksb`
  returned the baseline to **0/17**.

`docs/GOLDEN-IMAGES.md` documents the preload, the arm64 binfmt guard and how
to refresh the Trivy DB by rebuilding the golden image.
