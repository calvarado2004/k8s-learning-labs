# LabEnvironment manifests

`infra/labs/ckad.yaml`, `cka.yaml` and `cks.yaml` are the declarative
LabEnvironment contracts for the three tracks. They use `apiVersion:
learning.labs/v1`.

Each manifest records:

- VM shape/provider/template (all three currently share `k8s-learning-lab`);
- Kubernetes version and provisioner;
- seed script (the per-track original seed wrapper);
- scenario catalogue, course files, validator module and solution guide;
- answer-key and browser test entry points.

Validate and inspect them with:

```bash
.venv/bin/python tools/lab_iac.py validate all
.venv/bin/python tools/lab_iac.py show cks
```

All three tracks use the same shared single VM on purpose: only one track is
active at a time and switching reseeds it. A dedicated VM per track would
require multi-instance runtime changes (`docs/ADDING_A_LAB.md`).

Every path is checked by `tools/lab_iac.py` and the unit suite before a
destructive `lab.sh recreate` can proceed.
