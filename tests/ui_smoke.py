#!/usr/bin/env python3
"""Browser-level smoke test for the CKAD web UI (headless Chrome)."""
from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.request
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "artifacts"
OUT.mkdir(parents=True, exist_ok=True)
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
URL = os.environ.get("K8S_LAB_URL", "http://127.0.0.1:8877")
LAB_EXPECTATIONS = {
    "ckad": {"q1": "Ship the greeting image", "q11": "Find the retry code in the logs", "q1_solution": "registry.labs.local:5000/ckad/greeter:v1", "q11_solution": "BIRCH-47"},
    "ckadb": {"q1": "Build the staged status image", "q11": "Load the notifier settings with envFrom", "q1_solution": "registry.labs.local:5000/ckadb/status:v1", "q11_solution": "notifier-settings"},
    "ckab": {"q1": "Pin a node-local archive volume to one worker", "q11": "Create the docs-site ConfigMap the Deployment needs", "q1_solution": "job-archive", "q11_solution": "docs-site-config"},
    "cka": {"q1": "Delegate Pod inventory to a ServiceAccount", "q11": "Roll payments back to a known good release", "q1_solution": "pod-inventory", "q11_solution": "rollout undo"},
    "cks": {"q1": "Stop metadata egress on one port", "q11": "Run a Pod under the gVisor runtime", "q1_solution": "metadata-deny", "q11_solution": "handler: runsc"},
    "cksb": {"q1": "Lock down egress with a default-deny NetworkPolicy", "q11": "Allow only same-namespace app traffic to a service", "q1_solution": "egress-guard", "q11_solution": "ledger-from-app"},
}


def check(label: str, condition: bool, detail: str = "") -> None:
    print(("PASS " if condition else "FAIL ") + label + (f" — {detail}" if detail else ""))
    if not condition:
        raise AssertionError(label)


def main() -> int:
    with urllib.request.urlopen(URL + "/api/labs", timeout=5) as response:
        active_lab = json.load(response).get("active", "ckad")
    lab = os.environ.get("K8S_LAB_ID") or active_lab
    expected = LAB_EXPECTATIONS[lab]
    lab_url = f"{URL}/lab/{lab}"
    print(f"UI smoke target: {lab} ({lab_url})")
    console_errors: list[str] = []
    page_errors: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME, headless=True, args=["--no-sandbox"])
        context = browser.new_context(viewport={"width": 1600, "height": 1000}, device_scale_factor=1)
        page = context.new_page()
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        page.on("pageerror", lambda exc: page_errors.append(str(exc)))
        page.goto(lab_url, wait_until="domcontentloaded")
        page.wait_for_function("document.querySelectorAll('#questionSelect option').length === 17")
        page.wait_for_timeout(1600)
        check("Scenario selector populated", page.locator("#questionSelect option").count() == 17)
        check("Question 1 loads", page.locator("#questionTitle").inner_text() == expected["q1"])
        xfce = None
        for _ in range(80):
            xfce = next((frame for frame in page.frames if ":16082" in frame.url), None)
            if xfce is not None and xfce.locator("canvas").count() > 0:
                break
            page.wait_for_timeout(250)
        check("Live XFCE desktop iframe is visible", page.locator("#xfceFrame").is_visible())
        check("noVNC connected to the real XFCE session", xfce is not None and xfce.locator("canvas").count() > 0)
        check("noVNC shows the K8s Learning Labs XFCE display", xfce is not None and "K8s Learning Labs" in xfce.title())
        check("SVG icon sprite is active", page.locator("svg use").count() >= 15)
        page.locator(".dock-button.dock-docs").hover()
        page.wait_for_timeout(220)
        tip_opacity = page.evaluate(
            "getComputedStyle(document.querySelector('.dock-button.dock-docs'), '::after').opacity"
        )
        check("Dock tooltip appears on hover", tip_opacity == "1", f"opacity={tip_opacity}")
        page.screenshot(path=str(OUT / "ui-home.png"))

        # The dock opens the browser SSH terminal over the live XFCE desktop.
        page.locator(".dock-button.dock-terminal").click()
        page.wait_for_timeout(300)
        check("Terminal cover is hidden", "hidden" in (page.locator("#terminalCover").get_attribute("class") or ""))
        check("SSH prompt is visible", "candidate@labs-control" in page.locator("#terminal").inner_text())
        # Real keyboard input -> xterm -> WebSocket -> SSH -> VM shell.
        page.locator("#terminal .xterm-screen").click(position={"x": 120, "y": 30})
        page.keyboard.type("printf 'UI_TERMINAL_OK\\n'")
        page.keyboard.press("Enter")
        page.wait_for_function("document.querySelector('#terminal').innerText.includes('UI_TERMINAL_OK')", timeout=15000)
        terminal_text = page.locator("#terminal").inner_text()
        check("Terminal accepts real keyboard input", terminal_text.count("UI_TERMINAL_OK") >= 2)
        page.locator("#terminalWindow [data-window-action='close']").click()

        # Field Guide window from the lab-tools dock.
        page.locator(".dock-button.dock-docs").click()
        page.wait_for_timeout(300)
        check("Field Guide window opens", not page.locator("#guideWindow").is_hidden())
        check("Field Guide has kubectl content", "Generate, don't memorize" in page.locator("#guideWindow").inner_text())
        page.screenshot(path=str(OUT / "ui-guide.png"))
        page.locator("#guideWindow [data-window-action='close']").click()
        check("Field Guide closes", page.locator("#guideWindow").is_hidden())

        # Solution window updates with the selected scenario.
        page.locator(".dock-button.dock-solutions").click()
        page.wait_for_timeout(250)
        check("Solutions window opens", not page.locator("#solutionsWindow").is_hidden())
        check("Solution shows the expected first command", expected["q1_solution"] in page.locator("#solutionsBody").inner_text())
        page.screenshot(path=str(OUT / "ui-solutions.png"))
        page.locator("#questionSelect").select_option("11")
        page.wait_for_timeout(250)
        check("Question selection changes the scenario", page.locator("#questionTitle").inner_text() == expected["q11"])
        check("Solutions follow the selected question", expected["q11_solution"] in page.locator("#solutionsBody").inner_text())
        page.screenshot(path=str(OUT / "ui-question-11.png"))
        page.locator("#solutionsWindow [data-window-action='close']").click()
        page.locator("#questionSelect").select_option("1")

        # Score summary modal.
        page.locator(".dock-button.dock-score").click()
        check("Score summary opens", not page.locator("#modalBackdrop").is_hidden())
        check("Score summary lists 17 scenarios", page.locator(".score-table tbody tr").count() == 17)
        page.screenshot(path=str(OUT / "ui-score.png"))
        page.locator("#modalClose").click()
        check("Score summary closes", page.locator("#modalBackdrop").is_hidden())

        # Exam controls: pause / resume.
        page.locator("[data-menu='controls']").click()
        check("Exam Controls menu opens", not page.locator("#menu-controls").is_hidden())
        page.screenshot(path=str(OUT / "ui-controls-menu.png"))
        page.locator("#menu-controls [data-command='pause']").click()
        page.wait_for_timeout(400)
        check("Timer enters paused state", "is-paused" in (page.locator("#examPane").get_attribute("class") or ""))
        check("Pause caption is visible", "Timer paused" in page.locator("#timerState").inner_text())
        page.locator("[data-menu='controls']").click()
        page.locator("#menu-controls [data-command='pause']").click()
        page.wait_for_timeout(300)
        check("Timer resumes", "is-paused" not in (page.locator("#examPane").get_attribute("class") or ""))

        # Flag toggle.
        page.locator("#flagButton").click()
        page.wait_for_timeout(350)
        check("Flag toggle shows flagged chip", not page.locator("#questionFlaggedChip").is_hidden())
        page.locator("#flagButton").click()
        page.wait_for_timeout(350)
        check("Flag can be removed", page.locator("#questionFlaggedChip").is_hidden())

        # A failed check populates the visible result list.
        page.locator("#checkButton").click()
        page.wait_for_selector("#resultPanel:not([hidden])", timeout=20000)
        page.wait_for_timeout(300)
        check("Unanswered scenario reports not there yet", "Not there yet" in page.locator("#resultPanel").inner_text())
        check("Result includes check details", page.locator(".result-check-list li").count() >= 1)
        page.screenshot(path=str(OUT / "ui-check-result.png"))

        # Modal behavior / escape.
        page.locator("[data-menu='info']").click()
        page.locator("#menu-info [data-command='lab-info']").click()
        check("Lab information opens", not page.locator("#modalBackdrop").is_hidden())
        check("Lab information shows the cluster version", "v1.37.4" in page.locator("#modalBody").inner_text())
        page.keyboard.press("Escape")
        check("Escape closes the modal", page.locator("#modalBackdrop").is_hidden())

        # Narrow-screen layout still loads and shows the terminal.
        mobile = browser.new_context(viewport={"width": 430, "height": 932}, device_scale_factor=1)
        mp = mobile.new_page()
        mobile_errors: list[str] = []
        mp.on("pageerror", lambda exc: mobile_errors.append(str(exc)))
        mp.goto(lab_url, wait_until="domcontentloaded")
        mp.wait_for_function("document.querySelectorAll('#questionSelect option').length === 17")
        mp.wait_for_timeout(1400)
        mp.screenshot(path=str(OUT / "ui-mobile.png"), full_page=True)
        check("Mobile layout renders", mp.locator("#questionTitle").inner_text() == expected["q1"])
        check("Mobile live XFCE frame is present", mp.locator("#xfceFrame").count() == 1)
        check("No mobile page errors", not mobile_errors, str(mobile_errors))
        mobile.close()

        browser.close()

    check("No browser console errors", not console_errors, str(console_errors))
    check("No uncaught page errors", not page_errors, str(page_errors))
    print("UI smoke test passed.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as exc:
        print(f"UI smoke test stopped: {exc}", file=sys.stderr)
        raise SystemExit(1)
