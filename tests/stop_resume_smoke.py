#!/usr/bin/env python3
"""Exercise the active lab's Stop -> Start flow from the launcher card.

This intentionally stops the shared Lima VM and then boots it again. It checks
that the launcher stays alive, the timer is frozen while stopped, and the
preserved session resumes without reseeding.
"""
from __future__ import annotations

import json
import os
import sys
import time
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


def get_json(path: str) -> dict:
    with urllib.request.urlopen(URL + path, timeout=15) as response:
        return json.load(response)


def post(path: str, timeout: int = 600) -> dict:
    request = urllib.request.Request(URL + path, method="POST")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def main() -> int:
    lab = get_json("/api/labs")
    active = lab["active"]
    code = next(item["code"] for item in lab["labs"] if item["id"] == active)
    check("Active lab VM is running before the test", bool(lab.get("vmRunning")), lab.get("vmState", ""))

    before = get_json(f"/api/labs/{active}/state")
    errors: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME, headless=True, args=["--no-sandbox"])
        page = browser.new_context(viewport={"width": 1500, "height": 1000}).new_page()
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("console", lambda msg: errors.append("console: " + msg.text) if msg.type == "error" else None)
        page.goto(URL, wait_until="domcontentloaded")
        page.wait_for_selector(".lab-card:not(.skeleton)", timeout=15000)
        page.wait_for_timeout(500)

        stop = page.locator(".lab-card.is-active .lab-stop-button")
        check("Active lab card exposes its own Stop button", stop.count() == 1)
        check("Inactive lab cards do not show a Stop button", page.locator(".lab-stop-button").count() == 1)
        page.screenshot(path=str(OUT / "home-stop-button.png"), full_page=True)

        stop.click()
        check("Stop confirmation opens", not page.locator("#switchBackdrop").is_hidden())
        check("Stop confirmation names the lab", page.locator("#switchTitle").inner_text() == f"Stop {code} 2026?")
        check("Stop confirmation promises progress is preserved", "No work is lost" in page.locator("#switchBody").inner_text())
        page.wait_for_timeout(250)
        page.screenshot(path=str(OUT / "home-stop-confirm.png"))

        page.locator("#switchConfirm").click()
        page.wait_for_selector("#busyOverlay", state="visible", timeout=8000)
        print("  stopping the VM...")
        page.wait_for_selector(".lab-card.is-active .lab-status.stopped", timeout=300000)
        page.wait_for_timeout(500)

        stopped = get_json(f"/api/labs/{active}/state")
        check("VM is reported stopped", get_json("/api/labs").get("vmRunning") is False)
        check("State marks the session stopped", stopped.get("stopped") is True)
        check("Timer is frozen immediately after Stop", abs(stopped.get("elapsedMs", 0) - before.get("elapsedMs", 0)) < 90000,
              f"before={before.get('elapsedMs')}, stopped={stopped.get('elapsedMs')}")
        time.sleep(2)
        stopped_again = get_json(f"/api/labs/{active}/state")
        check("Timer stays frozen while the VM is stopped", stopped_again.get("elapsedMs") == stopped.get("elapsedMs"))
        check("Launcher reports the VM as stopped", "Lab VM stopped" in page.locator("#clusterPillText").inner_text())
        check("Stopped card offers Start, not Open", f"Start {code} 2026" in page.locator(".lab-card.is-active .lab-button").inner_text())
        check("Stop button is removed once stopped", page.locator(".lab-stop-button").count() == 0)
        page.screenshot(path=str(OUT / "home-stopped.png"), full_page=True)

        print("  starting the VM again...")
        page.locator(".lab-card.is-active .lab-button").click()
        page.wait_for_selector("#busyOverlay", state="visible", timeout=8000)
        page.wait_for_url(f"{URL}/lab/{active}", timeout=300000)
        page.wait_for_function("document.querySelectorAll('#questionSelect option').length === 17", timeout=30000)
        page.wait_for_timeout(500)

        resumed = get_json(f"/api/labs/{active}/state")
        check("VM is reported running after Start", get_json("/api/labs").get("vmRunning") is True)
        check("Session is marked running after Start", resumed.get("stopped") is False)
        check("Preserved elapsed time resumes without counting downtime",
              stopped_again.get("elapsedMs", 0) <= resumed.get("elapsedMs", 0) <= stopped_again.get("elapsedMs", 0) + 8000,
              f"stopped={stopped_again.get('elapsedMs')}, resumed={resumed.get('elapsedMs')}")
        check("Simulator loads after resume", page.locator("#questionTitle").is_visible())
        page.screenshot(path=str(OUT / f"simulator-resumed-{active}.png"))
        browser.close()
    check("No browser console/page errors", not errors, str(errors))
    print("Stop/resume smoke test passed.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as exc:
        print(f"Stop/resume smoke test stopped: {exc}", file=sys.stderr)
        print("If the VM was left stopped, start it with ./lab.sh up", file=sys.stderr)
        raise SystemExit(1)
