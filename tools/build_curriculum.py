#!/usr/bin/env python3
"""Build the three scenario catalogues and the public curriculum blueprint."""
from __future__ import annotations
import argparse
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODULES = {
    "ckad": ("tools/curriculum_ckad.py", ROOT / "data" / "scenarios.json"),
    "ckadb": ("tools/curriculum_ckadb.py", ROOT / "data" / "ckadb" / "scenarios.json"),
    "cka": ("tools/curriculum_cka.py", ROOT / "data" / "cka" / "scenarios.json"),
    "ckab": ("tools/curriculum_ckab.py", ROOT / "data" / "ckab" / "scenarios.json"),
    "cks": ("tools/curriculum_cks.py", ROOT / "data" / "cks" / "scenarios.json"),
    "cksb": ("tools/curriculum_cksb.py", ROOT / "data" / "cksb" / "scenarios.json"),
}
BLUEPRINT = {
    "source": "Linux Foundation / CNCF public exam competencies, retrieved 2026-12-29",
    "kubernetesVersion": "v1.37",
    "certifications": {
        "cka": {
            "name": "Certified Kubernetes Administrator",
            "url": "https://training.linuxfoundation.org/certification/certified-kubernetes-administrator-cka/",
            "domains": {
                "Storage": {"weight": 10, "topics": ["Implement storage classes and dynamic volume provisioning", "Configure volume types, access modes and reclaim policies", "Manage persistent volumes and persistent volume claims"]},
                "Troubleshooting": {"weight": 30, "topics": ["Troubleshoot clusters and nodes", "Troubleshoot cluster components", "Monitor cluster and application resource usage", "Manage and evaluate container output streams", "Troubleshoot services and networking"]},
                "Workloads & Scheduling": {"weight": 15, "topics": ["Understand application deployments and how to perform rolling update and rollbacks", "Use ConfigMaps and Secrets to configure applications", "Configure workload autoscaling", "Understand the primitives used to create robust, self-healing, application deployments", "Configure Pod admission and scheduling (limits, node affinity, etc.)"]},
                "Cluster Architecture, Installation & Configuration": {"weight": 25, "topics": ["Manage role based access control (RBAC)", "Prepare underlying infrastructure for installing a Kubernetes cluster", "Create and manage Kubernetes clusters using kubeadm", "Manage the lifecycle of Kubernetes clusters", "Implement and configure a highly-available control plane", "Use Helm and Kustomize to install cluster components", "Understand extension interfaces (CNI, CSI, CRI, etc.)", "Understand CRDs, install and configure operators"]},
                "Services & Networking": {"weight": 20, "topics": ["Understand connectivity between Pods", "Define and enforce Network Policies", "Use ClusterIP, NodePort, LoadBalancer service types and endpoints", "Use the Gateway API to manage Ingress traffic", "Know how to use Ingress controllers and Ingress resources", "Understand and use CoreDNS"]},
            },
        },
        "ckad": {
            "name": "Certified Kubernetes Application Developer",
            "url": "https://training.linuxfoundation.org/certification/certified-kubernetes-application-developer-ckad/",
            "domains": {
                "Application Design and Build": {"weight": 20, "topics": ["Define, build and modify container images", "Choose and use the right workload resource (Deployment, DaemonSet, CronJob, etc.)", "Understand multi-container Pod design patterns (e.g. sidecar, init and others)", "Utilize persistent and ephemeral volumes"]},
                "Application Deployment": {"weight": 20, "topics": ["Use Kubernetes primitives to implement common deployment strategies (e.g. blue/green or canary)", "Understand Deployments and how to perform rolling updates", "Use the Helm package manager to deploy existing packages", "Kustomize"]},
                "Application Observability and Maintenance": {"weight": 15, "topics": ["Understand API deprecations", "Implement probes and health checks", "Use built-in CLI tools to monitor Kubernetes applications", "Utilize container logs", "Debugging in Kubernetes"]},
                "Application Environment, Configuration and Security": {"weight": 25, "topics": ["Discover and use resources that extend Kubernetes (CRD, Operators)", "Understand authentication, authorization and admission control", "Understand requests, limits, quotas", "Understand ConfigMaps", "Define resource requirements", "Create & consume Secrets", "Understand ServiceAccounts", "Understand Application Security (SecurityContexts, Capabilities, etc.)"]},
                "Services and Networking": {"weight": 20, "topics": ["Demonstrate basic understanding of NetworkPolicies", "Provide and troubleshoot access to applications via services", "Use Ingress rules to expose applications"]},
            },
        },
        "cks": {
            "name": "Certified Kubernetes Security Specialist",
            "url": "https://training.linuxfoundation.org/certification/certified-kubernetes-security-specialist-cks/",
            "domains": {
                "Cluster Setup": {"weight": 15, "topics": ["Use Network security policies to restrict cluster level access", "Use CIS benchmark to review the security configuration of Kubernetes components (etcd, kubelet, kubedns, kubeapi)", "Properly set up Ingress with TLS", "Protect node metadata and endpoints", "Verify platform binaries before deploying"]},
                "Cluster Hardening": {"weight": 15, "topics": ["Use Role Based Access Controls to minimize exposure", "Exercise caution in using service accounts e.g. disable defaults, minimize permissions on newly created ones", "Restrict access to Kubernetes API", "Upgrade Kubernetes to avoid vulnerabilities"]},
                "System Hardening": {"weight": 10, "topics": ["Minimize host OS footprint (reduce attack surface)", "Using least-privilege identity and access management", "Minimize external access to the network", "Appropriately use kernel hardening tools such as AppArmor, seccomp"]},
                "Microservice Vulnerabilities": {"weight": 20, "topics": ["Use appropriate pod security standards", "Manage Kubernetes secrets", "Understand and implement isolation techniques (multi-tenancy, sandboxed containers, etc.)", "Implement Pod-to-Pod encryption (Cilium, Istio)"]},
                "Supply Chain Security": {"weight": 20, "topics": ["Minimize base image footprint", "Understand your supply chain (e.g. SBOM, CI/CD, artifact repositories)", "Secure your supply chain (permitted registries, sign and validate artifacts, etc.)", "Perform static analysis of user workloads and container images (e.g. Kubesec, KubeLinter)"]},
                "Monitoring, Logging and Runtime Security": {"weight": 20, "topics": ["Perform behavioral analytics to detect malicious activities", "Detect threats within physical infrastructure, apps, networks, data, users and workloads", "Investigate and identify phases of attack and bad actors within the environment", "Ensure immutability of containers at runtime", "Use Kubernetes audit logs to monitor access"]},
            },
        },
    },
}
def load(module_path: str):
    spec = importlib.util.spec_from_file_location("curriculum_module", ROOT / module_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod

def build() -> None:
    for lab, (module, output) in MODULES.items():
        mod = load(module)
        items = mod.SCENARIOS
        ids = [x["id"] for x in items]
        assert len(items) == 17 and ids == list(range(1, 18)), lab
        assert len({x["title"] for x in items}) == 17, lab
        assert all(x.get("domain") for x in items), lab
        cert_key = {"ckadb": "ckad", "ckab": "cka", "cksb": "cks"}.get(lab, lab)
        domains = BLUEPRINT["certifications"][cert_key]["domains"]
        assert all(x["domain"] in domains for x in items), lab
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps({"meta": mod.META, "scenarios": items}, indent=2, ensure_ascii=False) + "\n")
        print(f"wrote {output.relative_to(ROOT)} ({len(items)} exercises)")
    (ROOT / "data" / "blueprint.json").write_text(json.dumps(BLUEPRINT, indent=2, ensure_ascii=False) + "\n")
    # Public blueprint overview.
    lines = ["# Curriculum blueprint", "",
             "Original practice exercises from K8s Learning Labs, aligned with the public certification domains published by the Linux Foundation.",
             "The source URLs and full topics are in [`data/blueprint.json`](../data/blueprint.json).",
             "These are independent exercises: no exam capture, question text, asset or answer key from another provider is included.",
             "Kubernetes target: **v1.37**. Time limit: **120 minutes**; 17 exercises per lab (CKAD A, CKAD B, CKA A, CKA B, CKS A and CKS B) — one point each.", ""]
    for lab, meta in (("ckad", "CKAD A"), ("ckadb", "CKAD B"), ("cka", "CKA A"), ("ckab", "CKA B"), ("cks", "CKS A"), ("cksb", "CKS B")):
        mod = load(MODULES[lab][0])
        cert = BLUEPRINT["certifications"][{"ckadb": "ckad", "ckab": "cka", "cksb": "cks"}.get(lab, lab)]
        lines += [f"## {meta} — {cert['name']}", "", f"Official source: {cert['url']}", "",
                  "| Domain | Weight | Exercises |", "|---|---:|---|"]
        for domain, info in cert["domains"].items():
            ids = [str(x["id"]) for x in mod.SCENARIOS if x["domain"] == domain]
            lines.append(f"| {domain} | {info['weight']}% | {', '.join(ids)} |")
        lines += ["", "| # | Exercise | Domain | Topics |", "|---:|---|---|---|"]
        for x in mod.SCENARIOS:
            lines.append(f"| {x['id']:02d} | {x['title']} | {x['domain']} | {', '.join(x['topics'])} |")
        lines.append("")
    (ROOT / "docs" / "CURRICULUM.md").write_text("\n".join(lines).rstrip() + "\n")
    print("wrote docs/CURRICULUM.md")

    # Reference answer scripts, reconstructed from the scenario solutions.
    for lab, filename in (("ckad", "solve_all.sh"), ("ckadb", "solve_ckadb_all.sh"),
                           ("cka", "solve_cka_all.sh"), ("ckab", "solve_ckab_all.sh"), ("cks", "solve_cks_all.sh"), ("cksb", "solve_cksb_all.sh")):
        items = json.loads(MODULES[lab][1].read_text())["scenarios"]
        out = ["#!/usr/bin/env bash", f"# Reference answers for the 17 original {lab.upper()} exercises.", "set -Eeuo pipefail", ""]
        for x in items:
            out += ["say() { printf '\\n\\033[1;36m[%s]\\033[0m %s\\n' \"$1\" \"$2\"; }" if x["id"] == 1 else "", ""]
            out += [f"say {x['id']:02d} {json.dumps(x['title'])}"]
            for step in x.get("solution", []):
                out += [step.get("code", "")]
            out += [""]
        q=ROOT/'tests'/filename; q.write_text("\n".join([l for l in out if l != ""]).rstrip() + "\n")
        q.chmod(0o755)
        print("wrote", q.relative_to(ROOT))

        # One self-contained reference-answer script per exercise, used by
        # the per-exercise grading tests and useful for manual study.
        answer_dir = ROOT / "tests" / "answers"
        answer_dir.mkdir(parents=True, exist_ok=True)
        for x in items:
            blocks = [b.get("code", "") for b in x.get("solution", []) if b.get("code")]
            body = ["#!/usr/bin/env bash", f"# Reference answer: {lab.upper()} {x['id']:02d} — {x['title']}",
                    "set -Eeuo pipefail", ""]
            for block in blocks:
                body += [block.rstrip(), ""]
            qa = answer_dir / f"{lab}-{x['id']:02d}.sh"
            qa.write_text("\n".join(body).rstrip() + "\n")
            qa.chmod(0o755)
        print("wrote", len(items), "per-exercise answer scripts for", lab)

    # Companion worked-solution guides for the IaC manifests and offline study.
    labels = {"ckad": "CKAD A", "ckadb": "CKAD B", "cka": "CKA A", "ckab": "CKA B", "cks": "CKS A", "cksb": "CKS B"}
    for lab, filename in (("ckad", "CKAD-SOLUTIONS.md"), ("ckadb", "CKAD-B-SOLUTIONS.md"),
                           ("cka", "CKA-SOLUTIONS.md"), ("ckab", "CKA-B-SOLUTIONS.md"),
                           ("cks", "CKS-SOLUTIONS.md"), ("cksb", "CKS-B-SOLUTIONS.md")):
        mod = load(MODULES[lab][0])
        out = [f"# {labels.get(lab, lab.upper())} — worked solutions", "",
               "Original solutions for the K8s Learning Labs exercises. Try the task first;",
               "then compare one valid approach. Equivalent valid answers may exist.", ""]
        for x in mod.SCENARIOS:
            out += [f"## {x['id']:02d} · {x['title']}", "", x.get("prompt", ""), ""]
            for step in x.get("solution", []):
                out += [f"### {step.get('title', 'Step')}", ""]
                if step.get("text"):
                    out += [step["text"], ""]
                if step.get("code"):
                    out += ["```bash", step["code"], "```", ""]
            out += ["---", ""]
        (ROOT / "docs" / filename).write_text("\n".join(out).rstrip() + "\n")
        print(f"wrote docs/{filename}")

if __name__ == "__main__":
    build()
