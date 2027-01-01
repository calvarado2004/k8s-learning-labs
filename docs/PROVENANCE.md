# Provenance and originality audit

K8s Learning Labs' exercise content is original work written for this
repository. It is independently drafted from the **publicly published
certification domain outlines**; the platform does not reproduce any
third-party practice exam, screen capture, question set, answer key or
training course text.

## Sources used for the curriculum

Public Linux Foundation/CNCF certification pages retrieved 2026-12-29:

- <https://training.linuxfoundation.org/certification/certified-kubernetes-administrator-cka/>
- <https://training.linuxfoundation.org/certification/certified-kubernetes-application-developer-ckad/>
- <https://training.linuxfoundation.org/certification/certified-kubernetes-security-specialist-cks/>

The domain names, weights and high-level topic phrases from those public
outlines are recorded verbatim as facts in `data/blueprint.json` and
`docs/CURRICULUM.md`. Technical documentation links in each exercise point to
the public Kubernetes, Helm, Cilium, Gateway API, Trivy, Falco, kube-bench,
gVisor and CIS sources relevant to that topic. Those links are references, not
copied prose.

## Authorship trail

- `tools/curriculum_ckad.py`, `tools/curriculum_ckadb.py`,
  `tools/curriculum_cka.py` and `tools/curriculum_cks.py` are the authored
  source of truth for all 68 task prompts, hints, solutions, domains and
  topics. CKAD B is a second, independent 17-exercise CKAD practice set (the
  original CKAD set is presented as CKAD A); it uses the same official CKAD
  domain mapping.
- `tools/build_curriculum.py` deterministically generates:
  `data/scenarios.json`, `data/ckadb/scenarios.json`,
  `data/cka/scenarios.json`, `data/cks/scenarios.json`, `data/blueprint.json`,
  `docs/CURRICULUM.md`, the four `docs/*-SOLUTIONS.md` guides, the four track
  answer scripts and all 68 per-exercise `tests/answers/<lab>-NN.sh` scripts.
- `setup/seed_*.py`, `app/*validators.py`, `setup/*-course/` and the tests were
  then written against those original tasks.

## Overlap check against the superseded catalogue

Before replacing the old catalogue, an automated comparison measured the new
prompt text against the old captured text (word-level, after stripping HTML):

| Track | Same titles | Shared 8-word prompt windows | New 8-word windows |
|---|---:|---:|---:|
| CKAD | 0 / 17 | 0 | 871 |
| CKA | 0 / 17 | 0 | 781 |
| CKS | 0 / 17 | 0 | 807 |

No old prompt, captured bundle, raw question/answer extraction or old solution
document is included in this repository. The final authored CKS Falco wording
was rephrased after a single shared keyword window was identified, leaving zero
shared 8-word windows in all three tracks.

## Repository audit

`python tools/audit_originality.py` checks:

- all 68 scenarios are present across four labs (17 each), IDs unique within a lab and titles globally
  unique;
- every scenario maps to an official domain from `data/blueprint.json`;
- each track has a validator function for 1–17 and a per-exercise answer;
- no legacy provider brand markers, old captures (`.mhtml`/`.mht`/`.webarchive`)
  or old content bundles are present;
- the MIT license, font license and third-party notices exist.

Run it with:

```bash
.venv/bin/python tools/audit_originality.py
```

Expected summary: `scenarios=68 unique_titles=68 official_domains=16 legacy_hits=0 answer_scripts=68`
and `AUDIT OK`.

## License boundaries

The **MIT** license in `LICENSE` covers the original K8s Learning Labs code,
exercise prose, seed resources, validators, tests and documentation.

Third-party components retain their own licenses. In particular:

- **Open Sans** variable font: SIL Open Font License 1.1; license text is in
  `app/static/fonts/OFL.txt`.
- **xterm.js / xterm-addon-fit**: MIT; license text is in
  `app/static/vendor/XTERM-LICENSE.txt`.
- **Calico, ingress-nginx, metrics-server, Gateway API/NGINX Gateway Fabric
  manifests**: Apache License 2.0 from the respective upstream projects;
  upstream comments are retained in `manifests/upstream/`.
- Kubernetes, Helm, Trivy, kube-bench, gVisor, Falco, Cilium, XFCE, TigerVNC,
  noVNC/websockify and Ubuntu packages are installed at VM build time under
  their own upstream licenses; they are not redistributed in this repository.
- The Linux Foundation and CNCF certification names/domain lists belong to
  their respective organizations. They are referenced for study alignment; no
  endorsement is implied.

The repository is an independent study resource and is not affiliated with or
endorsed by the Linux Foundation or CNCF. No warranty is given; see `LICENSE`.
