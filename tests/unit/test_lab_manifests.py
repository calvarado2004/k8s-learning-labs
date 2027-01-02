"""Static/unit contracts that keep the three lab definitions coherent."""
from __future__ import annotations

import ast
import copy
import json
import re
from pathlib import Path

import pytest

from tools import lab_iac

ROOT = Path(__file__).resolve().parents[2]
REQUIRED_SCENARIO_FIELDS = {
    "id", "title", "category", "instance", "domain", "topics",
    "docs", "prompt", "hints", "solution", "points",
}


@pytest.mark.unit
def test_manifests_match_launcher_catalogue():
    labs = json.loads((ROOT / "data/labs.json").read_text())["labs"]
    manifest_names = sorted(path.stem for path in (ROOT / "infra/labs").glob("*.yaml"))
    assert manifest_names == sorted(item["id"] for item in labs) == ["cka", "ckab", "ckad", "ckadb", "cks", "cksb"]

    for definition in labs:
        document = lab_iac.load(definition["id"])
        assert document["apiVersion"] == "learning.labs/v1"
        assert document["kind"] == "LabEnvironment"
        assert document["metadata"]["code"] == definition["code"]
        assert document["metadata"]["number"] == definition["number"]
        assert document["spec"]["assets"]["scenarios"] == definition["scenarioFile"]


@pytest.mark.unit
def test_all_manifest_references_are_valid():
    for name in ("ckad", "ckadb", "cka", "ckab", "cks", "cksb"):
        assert lab_iac.problems(lab_iac.load(name)) == []


@pytest.mark.unit
def test_manifest_validation_catches_missing_files_and_versions():
    broken = copy.deepcopy(lab_iac.load("cks"))
    broken["spec"]["seed"]["script"] = "setup/does-not-exist.sh"
    broken["spec"]["kubernetes"]["version"] = "v1.0.0"
    issues = lab_iac.problems(broken)
    assert any("seed.script" in issue for issue in issues)
    assert any("Kubernetes version" in issue for issue in issues)


@pytest.mark.unit
@pytest.mark.parametrize("lab", ["ckad", "ckadb", "cka", "ckab", "cks", "cksb"])
def test_each_catalogue_has_17_complete_unique_scenarios(lab):
    path = ROOT / lab_iac.load(lab)["spec"]["assets"]["scenarios"]
    payload = json.loads(path.read_text())
    scenarios = payload["scenarios"]
    assert len(scenarios) == 17
    assert payload["meta"]["total"] == 17
    assert [item["id"] for item in scenarios] == list(range(1, 18))
    for scenario in scenarios:
        assert REQUIRED_SCENARIO_FIELDS <= scenario.keys(), (lab, scenario.get("id"))
        assert scenario["title"] and scenario["prompt"]
        assert isinstance(scenario["hints"], list) and scenario["hints"]
        assert scenario["solution"]


@pytest.mark.unit
@pytest.mark.parametrize("lab", ["ckad", "ckadb", "cka", "ckab", "cks", "cksb"])
def test_validator_module_exposes_a_function_per_scenario(lab):
    module_path = ROOT / lab_iac.load(lab)["spec"]["assets"]["validators"][0]
    tree = ast.parse(module_path.read_text())
    names = {
        node.name for node in tree.body
        if isinstance(node, ast.FunctionDef) and re.fullmatch(r"v\d+", node.name)
    }
    assert names == {f"v{number}" for number in range(1, 18)}


@pytest.mark.unit
def test_launcher_uses_cilium_name_and_has_stop_controls():
    ui = "\n".join(
        path.read_text(errors="ignore")
        for path in (ROOT / "app/static").rglob("*")
        if path.suffix in {".html", ".js", ".css"}
    )
    assert "Cilium" in ui
    assert not re.search(r"calico", ui, re.IGNORECASE)
    assert "data-lab-stop" in ui
    assert "showStopModal" in ui
    assert "startStoppedLab" in ui


@pytest.mark.unit
def test_stop_and_destroy_routes_exist():
    server = (ROOT / "app/server.py").read_text()
    assert '@app.post("/api/labs/{lab_id}/stop")' in server
    assert 'def lab_stop(' in server
    cli = (ROOT / "lab.sh").read_text()
    assert "cmd_destroy()" in cli
    assert "cmd_recreate()" in cli


@pytest.mark.unit
def test_root_shell_scripts_have_sh_extensions_and_execute_bash():
    for name in ("lab.sh", "webui.sh"):
        script = ROOT / name
        assert script.exists() and script.stat().st_mode & 0o111
        assert script.read_text().startswith("#!/usr/bin/env bash\n")
    assert (ROOT / "webui.sh").read_text().count('"$ROOT/lab.sh" web "$@"') == 1
    assert not (ROOT / "lab").exists()
    assert not (ROOT / "webui").exists()
