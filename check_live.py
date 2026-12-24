"""Browser smoke test for a running local instance with Chrome and Playwright."""

import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright, expect


def run():
    root = Path(os.getenv("ATLAS_DATA", "D:/DefectAtlasData")) / "mvtec"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        for width, height in [(1360, 915), (390, 844)]:
            page = browser.new_page(viewport=dict(width=width, height=height))
            errors = []
            page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
            page.set_default_timeout(10000)
            page.goto("http://127.0.0.1:8765/")
            expect(page.locator("#results")).to_be_visible(timeout=20000)
            assert page.locator("#decision").inner_text() == "Possible defect"
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            page.screenshot(path=f"artifacts/live-{width}.png", full_page=True)
            surface = page.locator("#surface")
            before = surface.screenshot()
            surface.press("ArrowLeft")
            assert before != surface.screenshot()
            page.locator("#models button").last.click()
            expect(page.locator("#modelname")).to_contain_text("Baseline")
            for mode in ("heat", "photo", "3d"):
                page.locator(f"[data-view='{mode}']").click()
                expect(page.locator(f"[data-view='{mode}']")).to_have_attribute(
                    "aria-pressed", "true"
                )
            page.locator("#file").set_input_files(root / "bottle/test/good/000.png")
            expect(page.locator("#source")).to_contain_text("Your photo")
            expect(page.locator("#decision")).to_have_text("No defect flagged")
            print(width, page.locator("#details").inner_text())
            with page.expect_download() as item:
                page.locator("#save").click()
            report = json.loads(item.value.path().read_text())
            assert report["patchcore"]["flagged"] is False and "photo" not in report
            with page.expect_response("**/api/predict") as rerun:
                page.select_option("#category", "screw")
            assert rerun.value.json()["category"] == "screw"
            expect(page.locator("#results")).to_be_visible()
            expect(page.locator("#source")).to_contain_text("Your photo")
            page.locator("#file").set_input_files(
                {"name": "bad.png", "mimeType": "image/png", "buffer": b"invalid"}
            )
            expect(page.locator("#message")).to_be_visible()
            expect(page.locator("#results")).to_be_hidden()
            page.select_option("#category", "metal_nut")
            expect(page.locator("#source")).to_contain_text("Defect sample")
            expect(page.locator("#results")).to_be_visible()
            page.locator("#normal").click()
            expect(page.locator("#source")).to_contain_text("Normal sample")
            assert not errors, errors
            page.close()
        browser.close()


if __name__ == "__main__":
    run()
