"""Playwright UI smoke tests for ResearchPilot frontend.

Requires the backend (port 8000) and frontend dev server (port 5173) running.
Uses the locally cached Playwright chromium build.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:5173")
CHROMIUM_EXE = Path.home() / "AppData/Local/ms-playwright/chromium-1243/chrome-win64/chrome.exe"

PAGES = [
    ("/", "Dashboard"),
    ("/profile", "Researcher Profile"),
    ("/discover", "Discover Papers"),
    ("/library", "My Library"),
    ("/reader", "AI Paper Reader"),
    ("/compare", "Compare Papers"),
    ("/gaps", "Research Gap Explorer"),
    ("/feasibility", "Feasibility"),
]


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        kwargs = {"executable_path": str(CHROMIUM_EXE)} if CHROMIUM_EXE.exists() else {}
        b = p.chromium.launch(**kwargs)
        yield b
        b.close()


@pytest.fixture()
def page(browser):
    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    pg = ctx.new_page()
    yield pg
    ctx.close()


def _collect_errors(pg):
    errors = []
    pg.on("console", lambda m: errors.append(f"{m.text} [{m.location.get('url', '')}]") if m.type == "error" else None)
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on(
        "response",
        lambda r: errors.append(f"{r.status} {r.url}")
        if r.status >= 400 and ":8000" in r.url
        else None,
    )
    return errors


@pytest.mark.parametrize("route,label", PAGES)
def test_page_loads(page, route, label):
    errors = _collect_errors(page)
    page.goto(FRONTEND_URL + route)
    page.wait_for_timeout(2500)
    assert label.lower() in page.content().lower(), f"{label} content missing at {route}"
    real_errors = [e for e in errors if "favicon" not in e and "vite.svg" not in e]
    assert not real_errors, f"errors on {route}: {real_errors}"


def test_health_indicator(page):
    page.goto(FRONTEND_URL)
    page.wait_for_timeout(2500)
    # Sidebar health card should show Gemini ready (key is configured in .env)
    body = page.content()
    assert "ResearchPilot" in body
    assert "Key Missing" not in body


def test_profile_demo_button(page):
    page.goto(FRONTEND_URL + "/profile")
    page.wait_for_timeout(1500)
    btn = page.get_by_role("button", name=re.compile("demo", re.I))
    if btn.count():
        btn.first.click()
        page.wait_for_timeout(1500)
        assert "Key Missing" not in page.content()
