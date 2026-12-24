"""End-to-end tests against the local app, using Chrome with MVTec examples."""

import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

URL = "http://127.0.0.1:8765/"


def run():
    root = Path(os.getenv("ATLAS_DATA", "D:/DefectAtlasData")) / "mvtec/bottle/test"
    files = [
        dict(
            name=f"bottle-{i + 1:02}.png",
            mimeType="image/png",
            buffer=(root / folder / img).read_bytes(),
        )
        for i, (folder, img) in enumerate(
            [
                ("good", "000.png"),
                ("broken_large", "000.png"),
                ("contamination", "000.png"),
                ("good", "001.png"),
            ]
        )
    ]
    invalid = dict(name="unreadable.png", mimeType="image/png", buffer=b"invalid")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        for width in (1360, 390):
            page = browser.new_page(viewport={"width": width, "height": 950})
            errors = []
            page.on("pageerror", lambda error, errors=errors: errors.append(str(error)))
            page.set_default_timeout(15000)
            page.goto(URL)
            expect(page.locator("#results")).to_be_visible()
            page.locator("#sampleBatch").click()
            expect(page.locator("#totals")).to_contain_text("2 inspected")
            expect(page.locator("#source")).to_contain_text("Normal sample")
            expect(page.locator("#drop")).to_be_enabled()
            upload = page.locator("#file")
            upload.set_input_files(files)
            expect(page.locator("#batchPdf")).to_be_visible()
            expect(page.locator("#source")).to_contain_text("Photo 1")
            expect(page.locator("#decision")).to_have_text("No defect flagged")
            page.locator("#queue button").nth(1).click()
            expect(page.locator("#source")).to_contain_text("Photo 2")
            expect(page.locator("#decision")).to_have_text("Possible defect")
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            page.screenshot(path=f"artifacts/batch-{width}.png", full_page=True)
            for control, name in [("batchPdf", "batch"), ("pdf", "single")]:
                with page.expect_download() as download:
                    page.locator("#" + control).click()
                download.value.save_as(f"artifacts/{name}.pdf")
            upload.set_input_files([*files, invalid])
            expect(page.locator("#totals")).to_contain_text("1 skipped")
            expect(page.locator("#queue button").last).to_be_disabled()
            with page.expect_download() as download:
                page.locator("#batchPdf").click()
            download.value.save_as("artifacts/mixed.pdf")
            page.locator("#clearBatch").click()
            expect(page.locator("#batch")).to_be_hidden()
            expect(page.locator("#drop")).to_be_enabled()
            upload.set_input_files([invalid] * 26)
            expect(page.locator("#batchError")).to_be_visible()
            upload.set_input_files([invalid] * 2)
            expect(page.locator("#totals")).to_contain_text("2 skipped")
            expect(page.locator("#results")).to_be_hidden()
            upload.set_input_files([files[0]] * 10)
            page.locator("#cancelBatch").click()
            expect(page.locator("#batchTitle")).to_contain_text("Stopped")
            expect(page.locator("#drop")).to_be_enabled()
            assert not errors, errors
            print(width, "batch checks passed")
            page.close()
        browser.close()


if __name__ == "__main__":
    run()
