"""Record a guided demo video of ResearchPilot using Playwright.

Plays through every feature while a screencast is captured, and writes
demo_assets/timeline.json mapping each narration scene to its video offset.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
FRONTEND_URL = "http://localhost:5173"
VIDEO_DIR = ROOT / "demo_assets" / "video" / "raw"
CHROMIUM_EXE = Path.home() / "AppData/Local/ms-playwright/chromium-1243/chrome-win64/chrome.exe"
DURATIONS = json.loads((ROOT / "demo_assets" / "durations.json").read_text())
SCENE_ORDER = [
    "intro", "profile", "discover", "library", "reader",
    "compare", "gaps", "feasibility", "outro",
]


def launch_kwargs() -> dict:
    return {"executable_path": str(CHROMIUM_EXE)} if CHROMIUM_EXE.exists() else {}


def wait_text(page, pattern: str, timeout: int) -> bool:
    try:
        page.wait_for_selector(f"text=/{pattern}/", timeout=timeout)
        return True
    except Exception:
        return False


def main() -> None:
    VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    timeline = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_kwargs())
        ctx = browser.new_context(
            viewport={"width": 1600, "height": 900},
            record_video_dir=str(VIDEO_DIR),
            record_video_size={"width": 1600, "height": 900},
        )
        page = ctx.new_page()

        t0 = time.time()

        def mark(scene: str):
            timeline[scene] = round(time.time() - t0, 2)
            print(f"[{timeline[scene]:7.2f}s] scene: {scene}", flush=True)

        def dwell(scene: str):
            target = DURATIONS[scene] + 2.0
            elapsed = time.time() - t0 - timeline[scene]
            remaining = target - elapsed
            if remaining > 0:
                page.wait_for_timeout(int(remaining * 1000))

        # --- intro / dashboard ---
        mark("intro")
        page.goto(FRONTEND_URL + "/", wait_until="networkidle")
        page.wait_for_timeout(1500)
        page.mouse.wheel(0, 300)
        page.wait_for_timeout(800)
        page.mouse.wheel(0, -300)
        dwell("intro")

        # --- profile ---
        mark("profile")
        page.goto(FRONTEND_URL + "/profile", wait_until="networkidle")
        page.wait_for_timeout(1200)
        demo_btn = page.get_by_role("button", name=re.compile("demo", re.I))
        if demo_btn.count():
            demo_btn.first.click()
            page.wait_for_timeout(2000)
            page.mouse.wheel(0, 400)
            page.wait_for_timeout(600)
            page.mouse.wheel(0, -400)
        dwell("profile")

        # --- discover ---
        mark("discover")
        page.goto(FRONTEND_URL + "/discover", wait_until="networkidle")
        page.wait_for_timeout(1000)
        page.get_by_placeholder(re.compile("efficient vision transformer", re.I)).fill(
            "lightweight object detection computer vision"
        )
        page.get_by_role("button", name=re.compile("^search$", re.I)).click()
        found = wait_text(page, "deduplicated papers", timeout=60000)
        print("discover results:", found, flush=True)
        page.mouse.wheel(0, 500)
        page.wait_for_timeout(2500)
        page.mouse.wheel(0, 500)
        page.wait_for_timeout(1500)
        dwell("discover")

        # --- library ---
        mark("library")
        page.goto(FRONTEND_URL + "/library", wait_until="networkidle")
        page.wait_for_timeout(1500)
        page.mouse.wheel(0, 450)
        page.wait_for_timeout(2500)
        page.mouse.wheel(0, -450)
        page.wait_for_timeout(800)
        dwell("library")

        # --- reader ---
        mark("reader")
        page.goto(FRONTEND_URL + "/reader", wait_until="networkidle")
        page.wait_for_timeout(3000)  # auto-select first processed paper + load PDF
        preset = page.get_by_role(
            "button",
            name=re.compile("Explain the proposed methodology", re.I),
        )
        if preset.count():
            preset.first.click()
            page.get_by_role("button", name=re.compile("^ask$", re.I)).click()
            answered = wait_text(
                page, "Retrieved Paper Passages|Grounded Explanation", timeout=120000
            )
            print("reader answer:", answered, flush=True)
            page.wait_for_timeout(2000)
            # click first page citation if present to jump the PDF
            cit = page.locator("button", has_text=re.compile(r"Page \d+"))
            if cit.count():
                cit.first.click()
                page.wait_for_timeout(2000)
        dwell("reader")

        # --- compare ---
        mark("compare")
        page.goto(FRONTEND_URL + "/compare", wait_until="networkidle")
        page.wait_for_timeout(2000)
        boxes = page.locator('input[type="checkbox"]')
        n = min(boxes.count(), 2)
        for i in range(n):
            boxes.nth(i).check()
            page.wait_for_timeout(300)
        page.locator("button", has_text=re.compile("compare", re.I)).last.click()
        compared = wait_text(page, "Comparison|comparison matrix|Limitation", timeout=120000)
        print("compare result:", compared, flush=True)
        page.wait_for_timeout(2500)
        page.mouse.wheel(0, 400)
        page.wait_for_timeout(1500)
        dwell("compare")

        # --- gaps ---
        mark("gaps")
        page.goto(FRONTEND_URL + "/gaps", wait_until="networkidle")
        page.wait_for_timeout(2000)
        boxes = page.locator('input[type="checkbox"]')
        n = min(boxes.count(), 2)
        for i in range(n):
            boxes.nth(i).check()
            page.wait_for_timeout(300)
        explore = page.locator("button", has_text=re.compile("Explore Gaps", re.I))
        if explore.count():
            explore.first.click()
            explored = wait_text(
                page, "research question|limitation|knowledge graph|gap", timeout=180000
            )
            print("gaps result:", explored, flush=True)
            page.wait_for_timeout(2500)
            page.mouse.wheel(0, 400)
            page.wait_for_timeout(1500)
        dwell("gaps")

        # --- feasibility ---
        mark("feasibility")
        page.goto(FRONTEND_URL + "/feasibility", wait_until="networkidle")
        page.wait_for_timeout(1500)
        page.locator("button", has_text=re.compile("Run Feasibility", re.I)).click()
        assessed = wait_text(page, "score|roadmap|feasib", timeout=120000)
        print("feasibility result:", assessed, flush=True)
        page.wait_for_timeout(2500)
        page.mouse.wheel(0, 400)
        page.wait_for_timeout(1500)
        dwell("feasibility")

        # --- outro ---
        mark("outro")
        page.goto(FRONTEND_URL + "/", wait_until="networkidle")
        page.wait_for_timeout(1200)
        dwell("outro")

        ctx.close()
        browser.close()

    out = ROOT / "demo_assets" / "timeline.json"
    out.write_text(json.dumps(timeline, indent=2), encoding="utf-8")
    print("timeline:", timeline)


if __name__ == "__main__":
    main()
