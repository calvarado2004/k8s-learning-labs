#!/usr/bin/env python3
"""Audit the K8s Learning Labs repository for original content and branding.

Run from the repository root:  .venv/bin/python tools/audit_originality.py

The check intentionally compares against legacy provider markers assembled from
hex so a brand name is not stored in this file. It is an engineering check, not
legal advice.
"""
from __future__ import annotations
import ast
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXCLUDE = {".git", ".venv", ".tools", "artifacts", ".pytest_cache", "__pycache__"}
BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".woff2", ".woff", ".ttf", ".zip", ".gz"}
LEGACY = [bytes.fromhex(x).decode() for x in (
    "6b696c6c6572", "6b696c6c65727368656c6c", "6b617461",
)]


def files():
    for path in ROOT.rglob("*"):
        if any(part in EXCLUDE for part in path.parts):
            continue
        if path.is_file() and path.suffix.lower() not in BINARY_SUFFIXES:
            yield path


def main() -> int:
    problems: list[str] = []
    # 1. No legacy brand mention, legacy URLs or captured bundles.
    hits = []
    for path in files():
        if path.name.lower().endswith((".mhtml", ".mht", ".webarchive")):
            problems.append(f"captured bundle present: {path.relative_to(ROOT)}")
        try:
            text = path.read_text(errors="ignore").lower()
        except OSError:
            continue
        for term in LEGACY:
            if re.search(rf"(?<![a-z]){re.escape(term)}(?![a-z])", text):
                hits.append(f"{path.relative_to(ROOT)}: legacy marker")
                break
    if hits:
        problems.extend(hits)
    # 2. Origin, shape, domain mapping, unique titles.
    blueprint = json.loads((ROOT / "data/blueprint.json").read_text())
    all_titles = set()
    scenario_count = 0
    for lab, rel in (("ckad", "data/scenarios.json"), ("ckadb", "data/ckadb/scenarios.json"),
                     ("cka", "data/cka/scenarios.json"), ("ckab", "data/ckab/scenarios.json"),
                     ("cks", "data/cks/scenarios.json"), ("cksb", "data/cksb/scenarios.json")):
        payload = json.loads((ROOT / rel).read_text())
        items = payload["scenarios"]
        scenario_count += len(items)
        domains = blueprint["certifications"][{"ckadb": "ckad", "ckab": "cka", "cksb": "cks"}.get(lab, lab)]["domains"]
        if len(items) != 17 or [x["id"] for x in items] != list(range(1, 18)):
            problems.append(f"{lab}: not exactly 17 numbered scenarios")
        for item in items:
            key = item["title"].strip().lower()
            if key in all_titles:
                problems.append(f"duplicate title: {item['title']}")
            all_titles.add(key)
            if item.get("domain") not in domains:
                problems.append(f"{lab}/{item.get('id')}: domain {item.get('domain')!r}")
            for field in ("title", "prompt", "hints", "solution", "docs", "topics"):
                if not item.get(field):
                    problems.append(f"{lab}/{item.get('id')}: missing {field}")
        if sum(1 for x in items if x.get("domain")) != 17:
            problems.append(f"{lab}: missing domain map")
        # Validator API.
        import importlib.util
        vpath = ROOT / "app" / ("validators.py" if lab == "ckad" else f"{lab}_validators.py")
        tree = ast.parse(vpath.read_text())
        names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef) and re.fullmatch(r"v\d+", n.name)}
        if names != {f"v{i}" for i in range(1, 18)}:
            problems.append(f"{lab}: validator functions missing")
        answers = list((ROOT / "tests/answers").glob(f"{lab}-*.sh"))
        if len(answers) != 17:
            problems.append(f"{lab}: expected 17 per-exercise answers, found {len(answers)}")
    if scenario_count != 102:
        problems.append(f"expected 102 scenarios, found {scenario_count}")
    # 3. License and generated artifacts exist.
    for required in ("LICENSE", "THIRD_PARTY_NOTICES.md", "app/static/fonts/OFL.txt",
                     "app/static/vendor/XTERM-LICENSE.txt", "docs/CURRICULUM.md",
                     "docs/PROVENANCE.md"):
        if not (ROOT / required).is_file():
            problems.append(f"missing provenance/license file: {required}")
    if "MIT License" not in (ROOT / "LICENSE").read_text():
        problems.append("LICENSE is not MIT")
    # 4. The authored catalogue keeps official URLs only in docs metadata.
    official = sum(1 for lab in ("ckad", "cka", "cks") for _ in blueprint["certifications"][lab]["domains"])
    print(f"scenarios={scenario_count} unique_titles={len(all_titles)} official_domains={official} "
          f"legacy_hits={len(hits)} answer_scripts={len(list((ROOT / 'tests/answers').glob('*.sh')))}")
    if problems:
        print("AUDIT FAILED")
        for item in problems[:60]:
            print(" -", item)
        return 1
    print("AUDIT OK: original catalogue, complete validators/answers, MIT and third-party notices, no legacy markers")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
