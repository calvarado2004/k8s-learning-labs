# Adding or changing a track

K8s Learning Labs currently implements six labs: **CKAD A**, **CKAD B**,
**CKA A**, **CKA B**, **CKS A** and **CKS B**. CKAD B, CKA B and CKS B are
second 17-exercise sets for the same certifications. They show how an
additional set is added: its own curriculum module, seed, validators, course
tree, data file, manifest and tests, reusing the certification's official
domain blueprint. Additional labs are a first-class extension: definitions
are declarative and tests are expected. CKS B also reuses the cluster-wide
kube-apiserver/kubelet baselines that `setup/cks-install.sh` backs up; any
new component change must be restored by `setup/seedlib.py` so lab switches
stay deterministic.

## 1. Define the original exercises

Do not import third-party exam questions or dumps. Write original tasks from public certification domains.

- Read the official domain/weight list and put a dated snapshot in `data/blueprint.json` (schema in `tools/build_curriculum.py`).
- Add `tools/curriculum_<id>.py` with `META` and a `SCENARIOS` list of exactly 17 items: `id`, `title`, `category`, `instance`, `domain`, `topics`, `docs` (public URLs), `prompt` (HTML prose), `hints`, `solution`, `points`.
- Add a course tree under `setup/<id>-course/` for files learners should edit (Dockerfile, Helm chart, Kustomize base, CRDs, TLS material etc.).
- Add a `data/...` scenario path in `data/labs.json`.
- Run `python tools/build_curriculum.py` to emit `data/scenarios.json`, solution docs and `tests/answers/<id>-NN.sh`.

## 2. Implement reset/seed and validators

- Add `setup/seed_<id>.py` plus a small `.sh` wrapper that runs it with `--reset`. The seed must start from a clean, reproducible state for all 17 exercises and write `/opt/k8s-learning-lab/active-lab`.
- Add `app/<id>_validators.py` exposing `v1` … `v17` and a `main()` that prints one JSON result. Use `Checks.add(..., weight=...)` so partial credit is meaningful and `passed` only when all checks pass. Prefer observing real behavior.
- Register the scenario/validator/seed path in `app/server.py` (`LAB_FILES`, `VALIDATOR_PATHS`, `SEED_PATHS`) and in `lab.sh` where it dispatches reset/switch.
- Add an `infra/labs/<id>.yaml` LabEnvironment manifest with `apiVersion: learning.labs/v1` and the correct paths.

## 3. Test it

- Extend `tests/unit/test_lab_manifests.py` for catalogue counts, per-exercise fields and domain membership.
- Add correct and wrong/partial test cases for new validators. The generated answer script is the correct path; baseline seed check must fail. For equivalent implementations, add targeted alternative-answer tests.
- Run `.venv/bin/python tools/lab_iac.py validate all`, `.venv/bin/python tools/audit_originality.py`, and the quick suite.
- Run the live answer-key suite. It asserts each exercise individually flips from not-passing to passed for a full point, then that check-all is 17/17.

## Constraints

- One shared VM, one active track. `spec.vm.instance` is pinned; running dedicated VMs per track requires changing the launcher's `VM_NAME` assumption and API state model.
- Do not remove `cilium-secrets`, `ingress-nginx`, `nginx-gateway` or `kube-system` during cleanup; they are shared infrastructure.
- Seed cleanup clears all non-protected namespaces; do not rely on leftover workloads.
- Generated files are owned by `tools/build_curriculum.py`; edit the catalogue module and regenerate.
