"""Per-exercise grading tests against the live lab VM.

Enable explicitly:
    RUN_ANSWER_KEYS=1 .venv/bin/pytest -q tests/e2e/test_answer_keys_e2e.py

For each track this switches/resets the track, calls /check-all to verify all
17 seeded exercises are not solved, applies the individual reference answer
for one exercise at a time, and asserts that validator passes for 1.0 point.
After all 17 are solved, /check-all must report 17/17 and 17 points.  It
restores the lab that was active before the test.
"""
from __future__ import annotations

import json
import os
import subprocess
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
URL = os.environ.get("K8S_LAB_URL", "http://127.0.0.1:8877")
RUN_ANSWER_KEYS = os.environ.get("RUN_ANSWER_KEYS") == "1"
LABS = ["ckad", "ckadb", "cka", "ckab", "cks", "cksb"]

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.answer_key,
    pytest.mark.skipif(
        not RUN_ANSWER_KEYS,
        reason="full answer key is slow/destructive: set RUN_ANSWER_KEYS=1",
    ),
]


def command(args: list[str], timeout: int, cwd: Path = ROOT) -> subprocess.CompletedProcess:
    proc = subprocess.run(args, cwd=str(cwd), text=True, capture_output=True, timeout=timeout)
    if proc.returncode != 0:
        pytest.fail(
            f"command failed ({proc.returncode}): {' '.join(map(str, args))}\n"
            f"--- stdout ---\n{proc.stdout[-4000:]}\n--- stderr ---\n{proc.stderr[-4000:]}"
        )
    return proc


def get_active() -> str:
    with urllib.request.urlopen(URL + "/api/labs", timeout=15) as response:
        return json.load(response)["active"]


def post_json(path: str, timeout: int) -> dict:
    request = urllib.request.Request(URL + path, method="POST")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def switch_lab(lab: str) -> None:
    command([str(ROOT / "lab.sh"), "switch", lab], timeout=900)


def reset_lab(lab: str) -> None:
    """Make sure the test starts from a fresh seeded state even if already active."""
    if get_active() == lab:
        command([str(ROOT / "lab.sh"), "reset", lab], timeout=900)
    else:
        switch_lab(lab)


def restore_lab(original: str) -> None:
    """Leave the lab selection and scorecard the way the test found it."""
    try:
        command([str(ROOT / "lab.sh"), "reset", original], timeout=900)
    except Exception:
        pass


@pytest.mark.parametrize("lab", LABS)
def test_each_exercise_from_wrong_to_full_score(lab):
    original = get_active()
    try:
        reset_lab(lab)
        baseline = post_json(f"/api/labs/{lab}/check-all", timeout=900)
        assert baseline["total"] == 17 and len(baseline["results"]) == 17
        # Every seeded exercise is wrong/unsolved; some may earn weighted partial
        # credit, but none may be fully accepted.
        assert baseline["passed"] == 0, [
            n for n, result in baseline["results"].items() if result.get("passed")
        ]
        assert baseline["pointsEarned"] < baseline["pointsPossible"]

        if lab == "ckad":
            # Wrong file content: the file-exists check passes but the code check
            # fails, proving weighted partial credit through the live API.
            command([str(ROOT / "lab.sh"), "ssh",
                     "mkdir -p /course/ckad/11 && printf 'WRONG-CODE' > /course/ckad/11/code.txt"],
                    timeout=120)
            partial = post_json("/api/labs/ckad/check/11", timeout=300)
            assert partial["passed"] is False
            assert 0 < partial["pointsEarned"] < partial["maxPoints"]
            assert partial["maxPoints"] == 1

        for number in range(1, 18):
            answer = ROOT / "tests" / "answers" / f"{lab}-{number:02d}.sh"
            assert answer.exists(), answer
            command(
                [str(ROOT / "lab.sh"), "ssh", f"bash /lab/tests/answers/{answer.name}"],
                timeout=900,
            )
            result = post_json(f"/api/labs/{lab}/check/{number}", timeout=300)
            assert result.get("passed"), (
                f"{lab} exercise {number} did not pass after its reference answer:\n"
                + json.dumps(result, indent=2)[-6000:]
            )
            assert result.get("maxPoints") == 1
            assert result.get("pointsEarned") == 1
            assert all(check.get("ok") for check in result.get("checks", []))

            if lab == "ckad" and number == 12:
                # Equivalent valid implementation: use envFrom refs instead of
                # the explicit key-specific env refs from the reference answer.
                patch = ('kubectl patch deployment storefront-api -n ckad-config '
                         '--type=json -p \'[{"op":"replace","path":"/spec/template/spec/containers/0/env","value":[]},'
                         '{"op":"add","path":"/spec/template/spec/containers/0/envFrom","value":['
                         '{"configMapRef":{"name":"storefront-settings"}},'
                         '{"secretRef":{"name":"storefront-secret"}}]}]\' && '
                         'kubectl rollout status deployment/storefront-api -n ckad-config --timeout=120s')
                command([str(ROOT / "lab.sh"), "ssh", patch], timeout=300)
                alternative = post_json("/api/labs/ckad/check/12", timeout=300)
                assert alternative["passed"], (
                    "envFrom alternative was not accepted:\n" + json.dumps(alternative, indent=2)[-4000:]
                )

        complete = post_json(f"/api/labs/{lab}/check-all", timeout=900)
        assert complete["passed"] == complete["total"] == 17
        assert complete["pointsEarned"] == complete["pointsPossible"] == 17
    finally:
        restore_lab(original)
