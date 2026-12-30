#!/usr/bin/env python3
"""Validate the declarative lab-environment manifests in infra/labs.

Usage:
    python3 tools/lab_iac.py validate all
    python3 tools/lab_iac.py validate cks
    python3 tools/lab_iac.py show cks
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SPEC_DIR = ROOT / "infra" / "labs"
REQUIRED_FILES = (
    "spec.vm.template",
    "spec.kubernetes.provisioner",
    "spec.seed.script",
    "spec.assets.scenarios",
    "spec.assets.course",
    "spec.assets.solutions",
)
REQUIRED_VALIDATORS = "spec.assets.validators"


def lookup(doc: dict, dotted: str) -> object:
    value: object = doc
    for part in dotted.split("."):
        if isinstance(value, dict):
            value = value.get(part)
        elif isinstance(value, list):
            try:
                value = value[int(part)]
            except (ValueError, IndexError):
                return None
        else:
            return None
    return value


def load(lab_id: str) -> dict:
    path = SPEC_DIR / f"{lab_id}.yaml"
    if not path.exists():
        raise SystemExit(f"Unknown lab {lab_id!r}: {path} does not exist")
    return yaml.safe_load(path.read_text())


def problems(doc: dict) -> list[str]:
    found: list[str] = []
    for field in REQUIRED_FILES:
        value = lookup(doc, field)
        if not value or not (ROOT / str(value)).exists():
            found.append(f"missing path for {field}: {value!r}")
    validators = lookup(doc, REQUIRED_VALIDATORS) or []
    if not validators:
        found.append("spec.assets.validators is empty")
    for value in validators:
        if not (ROOT / str(value)).exists():
            found.append(f"missing validator: {value!r}")
    version = lookup(doc, "spec.kubernetes.version")
    if not version or not str(version).startswith("v1.37."):
        found.append(f"unexpected Kubernetes version: {version!r}")
    return found


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["validate", "show"])
    parser.add_argument("lab", help="ckad, cka, cks or all")
    args = parser.parse_args()
    names = sorted(p.stem for p in SPEC_DIR.glob("*.yaml")) if args.lab == "all" else [args.lab]
    bad = False
    for name in names:
        doc = load(name)
        if args.command == "show":
            print(json.dumps(doc, indent=2))
        else:
            issues = problems(doc)
            print(f"{name}: " + ("OK" if not issues else "; ".join(issues)))
            bad = bad or bool(issues)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
