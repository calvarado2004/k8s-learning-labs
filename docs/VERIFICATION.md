# Verification record — 2026-12-29

Environment: macOS arm64; Lima VM `k8s-learning-lab`; Ubuntu 24.04; Kubernetes v1.37.4; 3 Ready nodes (`labs-control`, `labs-worker-1`, `labs-worker-2`); web UI `127.0.0.1:8877`; noVNC `127.0.0.1:16082`.

## Quick, hermetic suite

```text
.venv/bin/python -m pytest -q
40 passed, 11 skipped in 0.45s
```

It covers catalogue integrity, 17 validator functions per track, manifest paths, all 51 per-exercise answer files, weighted partial-credit logic, the originality audit, timers/lifecycle APIs and UI invariants. No VM is touched.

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
scenarios=51 unique_titles=51 official_domains=16 legacy_hits=0 answer_scripts=51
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
