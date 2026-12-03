"""Playwright browser E2E smoke & workflow tests for MakkalVoice."""
from __future__ import annotations

import os
import sys
from pathlib import Path
import pytest
from playwright.sync_api import sync_playwright

FRONTEND_URL = os.environ.get("MAKKALVOICE_URL", "http://localhost:5173")


def test_login_language_toggle_and_role_portals():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()

        console_errors = []
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)

        # 1. Visit Login page (Tamil default) & toggle Tamil <-> English
        page.goto(f"{FRONTEND_URL}/login", wait_until="networkidle")
        assert "MakkalVoice" in page.title()
        body_text = page.inner_text("body")
        assert "மக்கள் குரல்" in body_text

        page.get_by_test_id("lang-toggle").click()
        assert "Public Citizen (OTP)" in page.inner_text("body")
        page.get_by_test_id("lang-toggle").click()
        assert "பொதுமக்கள்" in page.inner_text("body")

        # 2. Public OTP login -> verify home dashboard, real Coimbatore map, & profile plagiarism standing
        page.get_by_role("button", name="OTP பெறுக").click()
        page.wait_for_timeout(800)
        page.get_by_role("button", name="சரிபார்த்து உள்நுழைக").click()
        page.wait_for_url("**/public", timeout=15000)
        page.wait_for_timeout(1200)
        assert "100" in page.inner_text("body")
        assert page.locator(".leaflet-container").count() >= 1
        page.goto(f"{FRONTEND_URL}/public/profile", wait_until="networkidle")
        page.wait_for_timeout(600)
        prof_text = page.inner_text("main")
        assert "Plagiarism Strikes" in prof_text
        assert "Future Complaint Focus" in prof_text

        # Logout
        page.get_by_role("button", name="வெளியேறு").click()
        page.wait_for_url("**/login", timeout=10000)

        # 3. Worker login -> verify dashboard, tasks list, completed history, infrastructure map, and Before/After evidence + live upload
        page.get_by_role("button", name="களப் பணியாளர்").click()
        page.get_by_role("button", name="உள்நுழைக").click()
        page.wait_for_url("**/worker", timeout=15000)
        page.wait_for_timeout(1000)
        assert "WRK-RDS-01" in page.inner_text("body")
        page.goto(f"{FRONTEND_URL}/worker/history", wait_until="networkidle")
        page.wait_for_timeout(800)
        assert "No matching records found" not in page.inner_text("main")
        assert page.locator("img[alt^='After ']").count() >= 1
        page.goto(f"{FRONTEND_URL}/worker/tasks/2", wait_until="networkidle")
        page.wait_for_timeout(800)
        assert page.locator("img[alt^='Before complaint #2']").first.evaluate("el => el.complete && el.naturalWidth > 0")
        assert page.locator("img[alt^='After complaint #2']").first.evaluate("el => el.complete && el.naturalWidth > 0")
        page.goto(f"{FRONTEND_URL}/worker/tasks/1", wait_until="networkidle")
        page.wait_for_timeout(800)
        before_img = page.locator("img[alt^='Before complaint #1']").first
        assert before_img.evaluate("el => el.complete && el.naturalWidth > 0")
        clean_road = str(Path(__file__).resolve().parents[1] / "data" / "raw" / "existing_downloads" / "mendeley_zndzygc3p3" / "samples" / "garbage_yes_or_pothole" / "02_img (10).jpg")
        page.locator("input[type='file']").set_input_files(clean_road)
        preview_img = page.locator("img[alt='Selected repair preview']")
        assert preview_img.evaluate("el => el.complete && el.naturalWidth > 0")
        page.get_by_role("button", name="Upload Repair Proof").click()
        page.wait_for_selector("text=Repair proof uploaded:", timeout=25000)
        page.wait_for_timeout(800)
        assert "ELIGIBLE_FOR_VERIFICATION" in page.inner_text("main")
        after_img = page.locator("img[alt^='After complaint #1']").first
        assert after_img.evaluate("el => el.complete && el.naturalWidth > 0")
        page.goto(f"{FRONTEND_URL}/worker/map", wait_until="networkidle")
        assert page.locator(".leaflet-container").count() >= 1

        # Logout
        page.get_by_role("button", name="வெளியேறு").click()
        page.wait_for_url("**/login", timeout=10000)

        # 4. Admin 2FA login -> verify heatmap, budget simulator, predictive, datasets
        page.get_by_role("button", name="நிர்வாக அதிகாரி (2FA)").click()
        page.get_by_role("button", name="Step 1: Verify Password & Issue 2FA").click()
        page.wait_for_timeout(800)
        page.get_by_role("button", name="சரிபார்த்து உள்நுழைக").click()
        page.wait_for_url("**/admin", timeout=15000)
        page.wait_for_timeout(1000)
        admin_text = page.inner_text("body")
        assert "MakkalVoice CCMC Command Overview" in admin_text
        assert "Dr. Selvamani (Commissioner Demo)" in admin_text
        assert "IAS" not in admin_text

        page.goto(f"{FRONTEND_URL}/admin/heatmap", wait_until="networkidle")
        assert page.locator(".leaflet-container").count() >= 1

        page.goto(f"{FRONTEND_URL}/admin/budget", wait_until="networkidle")
        page.wait_for_timeout(1000)
        assert "TN PWD" in page.inner_text("body")

        page.goto(f"{FRONTEND_URL}/admin/datasets", wait_until="networkidle")
        page.wait_for_timeout(1000)
        assert "1826" in page.inner_text("body")

        page.goto(f"{FRONTEND_URL}/admin/predictive", wait_until="networkidle")
        page.wait_for_timeout(1000)
        assert "Waterlogging" in page.inner_text("body")

        page.goto(f"{FRONTEND_URL}/admin/ownership-graph", wait_until="networkidle")
        page.wait_for_timeout(1000)
        assert "NetworkX" in page.inner_text("body")

        page.goto(f"{FRONTEND_URL}/admin/audit", wait_until="networkidle")
        page.wait_for_timeout(1000)
        assert "Inequality Ratio" in page.inner_text("body")

        assert len(console_errors) == 0, f"Browser console errors detected: {console_errors}"
        browser.close()
    root_dir = str(Path(__file__).resolve().parents[1])
    if root_dir not in sys.path:
        sys.path.insert(0, root_dir)
    from scripts.fix_existing_complaint_evidence import main as cleanup_and_restore
    cleanup_and_restore()
