"""Compare browser and reference decisions for the two example images per product."""

import json
import os
from pathlib import Path
from check_browser import site
from playwright.sync_api import sync_playwright, expect


def run(web):
    base = Path(os.getenv("ATLAS_DATA", "D:/DefectAtlasData")) / "mvtec"
    categories = json.loads((web / "models/index.json").read_text())["categories"]
    assert len(categories) == 15
    failures = []
    with site(str(web)) as url, sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page()
        page.set_default_timeout(30000)
        page.goto(url)
        expect(page.locator("#results")).to_be_visible()
        for cat in categories:
            page.select_option("#category", cat)
            page.wait_for_function("!busy")
            for kind in ["normal", "defect"]:
                path = next(
                    p
                    for p in sorted((base / cat / "test").glob("*/*.png"))
                    if (p.parent.name == "good") == (kind == "normal")
                )
                wanted = json.loads((web / f"models/{cat}-{kind}.json").read_text())
                page.locator("#file").set_input_files(path)
                page.wait_for_function("!busy")
                got = page.evaluate("current")
                assert got and got["category"] == cat and got["source"] == "Your photo"
                for key in ["patchcore", "baseline"]:
                    if got[key]["flagged"] != wanted[key]["flagged"]:
                        failures.append((cat, kind, key, wanted[key], got[key]))
            print("Checked", cat, flush=True)
        browser.close()
    assert not failures, failures
    print("Both model decisions match across 30 files.")


if __name__ == "__main__":
    run(Path("artifacts/web"))
