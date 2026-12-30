# Third-party notices

The MIT license in [`LICENSE`](LICENSE) covers the original K8s Learning Labs
platform code, exercise text, seed resources and validators.

Bundled or fetched third-party components remain under their own licenses:

| Component | License | Notice |
|---|---|---|
| xterm.js and xterm-addon-fit in `app/static/vendor/` | MIT | `app/static/vendor/XTERM-LICENSE.txt` |
| Open Sans variable font in `app/static/fonts/` | SIL Open Font License 1.1 | `app/static/fonts/OFL.txt` |
| Calico, incoming Kubernetes add-on manifests and Gateway API CRDs in `manifests/upstream/` | Apache License 2.0 (upstream project licenses) | Retain upstream headers; see the respective project repositories |
| XFCE, TigerVNC, noVNC/websockify, Ubuntu packages | Their packaged upstream licenses | Installed from Ubuntu repositories inside the disposable lab VM |
| Kubernetes, Helm, Trivy, kube-bench, gVisor, Falco, Cilium and other binaries referenced by the labs | Their upstream licenses | Downloaded from their official release channels at build time |

The original curriculum in `data/` and `tools/curriculum_*.py` was written for
this repository from the public Linux Foundation/CNCF certification domain
outlines. No third-party exam capture, question bank, answer key or lesson
prose is included. See [`docs/PROVENANCE.md`](docs/PROVENANCE.md) for the audit.
