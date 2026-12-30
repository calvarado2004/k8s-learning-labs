#!/usr/bin/env python3
"""Browser smoke test for the K8s Learning Labs launcher."""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "artifacts"
OUT.mkdir(parents=True, exist_ok=True)
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
URL = os.environ.get("K8S_LAB_URL", "http://127.0.0.1:8877")


def check(label: str, condition: bool, detail: str = "") -> None:
    print(("PASS " if condition else "FAIL ") + label + (f" — {detail}" if detail else ""))
    if not condition:
        raise AssertionError(label)


def main() -> int:
    with urllib.request.urlopen(URL + "/api/labs", timeout=5) as response:
        api_labs = json.load(response)
    active = api_labs.get("active")
    other = next((item["id"] for item in api_labs["labs"] if item["id"] != active), None)
    errors: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME, headless=True, args=["--no-sandbox"])
        page = browser.new_context(viewport={"width": 1600, "height": 1000}).new_page()
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("console", lambda msg: errors.append("console: " + msg.text) if msg.type == "error" else None)
        page.goto(URL, wait_until="domcontentloaded")
        page.wait_for_selector(".lab-card:not(.skeleton)", timeout=15000)
        page.wait_for_timeout(700)
        check("Launcher renders all lab cards", page.locator(".lab-card:not(.skeleton)").count() == len(api_labs["labs"]) == 3)
        check("Active lab is highlighted", page.locator(".lab-card.is-active").get_attribute("data-lab") == active)
        check("Active lab card has a Stop button", page.locator(".lab-card.is-active .lab-stop-button").count() == 1)
        check("Stop is scoped to the running lab card", page.locator(".lab-stop-button").count() == 1)
        check("Inactive lab is labelled Available", page.locator(f".lab-card[data-lab='{other}'] .lab-status").inner_text().strip() == "Available")
        grid_text = page.locator(".lab-grid").inner_text()
        check("All exam names are shown", all(item["name"] in grid_text for item in api_labs["labs"]))
        console_text = page.locator(".cluster-console").inner_text()
        check("Cluster console names the active CNI (Cilium, not Calico)", "Cilium" in console_text and "Calico" not in console_text)
        check("Live node list is populated", page.locator(".node-chip").count() >= 3)
        check("Destroy-cluster control is available", page.locator("#destroyClusterButton").count() == 1)
        page.locator("#destroyClusterButton").click()
        check("Destroy-cluster confirmation names the active lab",
              page.locator("#switchTitle").inner_text() == f"Destroy the {active.upper()} 2026 cluster?")
        check("Destroy confirmation points to Deploy from scratch", "Deploy from scratch" in page.locator("#switchBody").inner_text())
        page.locator("#switchStay").click()
        check("Keeping the cluster closes the destroy confirmation", page.locator("#switchBackdrop").is_hidden())
        page.screenshot(path=str(OUT / "home.png"), full_page=True)

        # Selecting the inactive lab opens the confirmation and does not change state until confirmed.
        page.locator(f".lab-card[data-lab='{other}'] .lab-button").click()
        check("Switch confirmation opens", not page.locator("#switchBackdrop").is_hidden())
        page.wait_for_timeout(260)
        check("Switch title names the target", page.locator("#switchTitle").inner_text() == f"Start {other.upper()} 2026?")
        check("Switch warning explains the reseed", "full switch" in page.locator("#switchBody").inner_text())
        page.screenshot(path=str(OUT / "home-switch-modal.png"))
        page.locator("#switchStay").click()
        check("Stay closes the confirmation", page.locator("#switchBackdrop").is_hidden())
        check("Cancelled switch leaves active lab unchanged", json.load(urllib.request.urlopen(URL + "/api/labs", timeout=5))["active"] == active)

        # Opening the active lab button navigates to the simulator without reseeding.
        page.locator(f".lab-card[data-lab='{active}'] .lab-button").click()
        page.wait_for_url(f"{URL}/lab/{active}")
        page.wait_for_function("document.querySelectorAll('#questionSelect option').length === 17", timeout=15000)
        page.wait_for_timeout(700)
        check("Active-lab button opens the simulator", page.locator("#questionTitle").is_visible())
        check("Simulator brand uses the active lab code", active.upper() in page.locator("#brandEdition").inner_text())
        check("Launcher link is available from the simulator", page.locator("a.brand").get_attribute("href") == "/")
        page.screenshot(path=str(OUT / f"simulator-{active}.png"))

        # Return home and verify the responsive launcher.
        page.goto(URL, wait_until="domcontentloaded")
        page.wait_for_selector(".lab-card:not(.skeleton)", timeout=15000)
        page.wait_for_timeout(300)
        mobile = browser.new_context(viewport={"width": 430, "height": 932}).new_page()
        mobile.goto(URL, wait_until="domcontentloaded")
        mobile.wait_for_selector(".lab-card:not(.skeleton)", timeout=15000)
        mobile.wait_for_timeout(350)
        mobile.screenshot(path=str(OUT / "home-mobile.png"), full_page=True)
        check("Mobile launcher renders all cards", mobile.locator(".lab-card:not(.skeleton)").count() == 3)
        check("Mobile launcher has no horizontal overflow", not mobile.evaluate("document.documentElement.scrollWidth > window.innerWidth"))
        mobile.close()
        browser.close()
    check("No browser console/page errors", not errors, str(errors))
    print("Launcher smoke test passed.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as exc:
        print(f"Launcher smoke test stopped: {exc}", file=sys.stderr)
        raise SystemExit(1)
