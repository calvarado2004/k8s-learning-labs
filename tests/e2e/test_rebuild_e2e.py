"""Destructive from-scratch IaC rebuild E2E test.

This deletes the shared lab VM and rebuilds CKS from the manifest. It is gated
behind both RUN_E2E=1 and RUN_REBUILD=1 so an ordinary E2E run never wipes a
user's session.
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
RUN = os.environ.get("RUN_E2E") == "1" and os.environ.get("RUN_REBUILD") == "1"

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.rebuild,
    pytest.mark.skipif(
        not RUN,
        reason="destroys the VM; set RUN_E2E=1 RUN_REBUILD=1 to enable",
    ),
]


def test_recreate_cks_from_iac_manifest():
    proc = subprocess.run(
        [str(ROOT / "lab.sh"), "recreate", "cks", "--yes"],
        cwd=str(ROOT), text=True, capture_output=True, timeout=3600,
    )
    assert proc.returncode == 0, (proc.stdout[-4000:] + "\n" + proc.stderr[-4000:])

    with urllib.request.urlopen(URL + "/api/labs", timeout=15) as response:
        labs = json.load(response)
    assert labs["active"] == "cks"
    assert labs["vmRunning"] is True
    with urllib.request.urlopen(URL + "/api/health", timeout=15) as response:
        health = json.load(response)
    assert health["cluster"] == "ready"
    assert health["readyNodes"] == health["totalNodes"] == 3

    request = urllib.request.Request(URL + "/api/labs/cks/check-all", method="POST")
    with urllib.request.urlopen(request, timeout=600) as response:
        baseline = json.load(response)
    assert baseline["passed"] == 0
    assert baseline["total"] == 17
