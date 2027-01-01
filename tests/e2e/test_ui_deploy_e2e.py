"""UI-driven destructive rebuild: Destroy cluster → Deploy from scratch → progress.

Doubly gated so an ordinary E2E run does not wipe the active lab:
    RUN_E2E=1 RUN_REBUILD=1 .venv/bin/pytest -q tests/e2e/test_ui_deploy_e2e.py
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
URL = os.environ.get("K8S_LAB_URL", "http://127.0.0.1:8877")
OUT = ROOT / "tests" / "artifacts"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
RUN = os.environ.get("RUN_E2E") == "1" and os.environ.get("RUN_REBUILD") == "1"

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.rebuild,
    pytest.mark.skipif(
        not RUN,
        reason="destroys the VM and rebuilds it: set RUN_E2E=1 RUN_REBUILD=1",
    ),
]


def get_json(path: str) -> dict:
    with urllib.request.urlopen(URL + path, timeout=30) as response:
        return json.load(response)


def test_destroy_cluster_then_deploy_from_scratch_with_progress():
    labs = get_json("/api/labs")
    active = labs["active"]
    code = next(item["code"] for item in labs["labs"] if item["id"] == active)
    started_with_cluster = labs.get("vmExists") is True
    if started_with_cluster:
        assert labs.get("vmRunning") is True

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME, headless=True, args=["--no-sandbox"])
        page = browser.new_context(viewport={"width": 1500, "height": 1000}).new_page()
        page.goto(URL, wait_until="domcontentloaded")

        if started_with_cluster:
            page.wait_for_selector(".lab-card:not(.skeleton)", timeout=20000)
            # 1. Destroy the current cluster through the UI.
            page.locator("#destroyClusterButton").click()
            assert page.locator("#switchTitle").inner_text() == f"Destroy the {code} 2026 cluster?"
            assert "Deploy from scratch" in page.locator("#switchBody").inner_text()
            page.locator("#switchConfirm").click()
            page.wait_for_selector("#setupPanel:not([hidden])", timeout=300000)
        else:
            # A previous interrupted run may leave the launcher already in the
            # no-cluster state. Resume with the deploy half of the same test.
            page.wait_for_selector("#setupPanel:not([hidden])", timeout=30000)
        page.wait_for_selector("#setupDeployButton:visible", timeout=30000)
        assert page.locator("#setupTitle").inner_text() == "Deploy a lab from scratch"
        assert page.locator("#setupLabSelect option").count() == 4
        assert page.locator("#setupLabSelect").input_value() == active
        assert page.locator("#labs").is_hidden()
        assert get_json("/api/labs")["vmExists"] is False
        page.screenshot(path=str(OUT / "home-no-cluster.png"), full_page=True)

        # 2. Deploy the selected lab from scratch and watch live build progress.
        page.locator("#setupDeployButton").click()
        page.wait_for_selector("#setupProgress:not([hidden])", timeout=30000)
        page.wait_for_selector("#setupKicker:has-text('BUILDING CLUSTER')", timeout=30000)

        seen: set[tuple[int, str, str]] = set()
        deadline = time.time() + 1800
        while time.time() < deadline:
            if "/lab/" in page.url:
                break
            data = get_json("/api/labs")
            build = data.get("setup")
            if build:
                seen.add((int(build.get("step", 0)), str(build.get("title", "")), str(build.get("detail", ""))))
            page.wait_for_timeout(1000)

        assert "/lab/" in page.url, "UI did not navigate to the rebuilt simulator"
        assert page.url.rstrip("/").endswith(f"/lab/{active}")
        page.wait_for_function("document.querySelectorAll('#questionSelect option').length === 17", timeout=60000)
        assert any(step >= 2 for step, _title, _detail in seen), seen
        assert [step for step, _title, _detail in seen], "no build progress was exposed"
        assert any(title or detail for _step, title, detail in seen)
        page.screenshot(path=str(OUT / "simulator-after-ui-deploy.png"))
        browser.close()

    after = get_json("/api/labs")
    assert after["active"] == active
    assert after["vmExists"] is True
    assert after["vmRunning"] is True
    assert after.get("setup") is None
    health = get_json("/api/health")
    assert health["cluster"] == "ready"
    assert health["readyNodes"] == health["totalNodes"] == 3
