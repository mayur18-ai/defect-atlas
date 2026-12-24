"""Test the offline benchmark with Chrome and Playwright."""

import csv
from pathlib import Path

from playwright.sync_api import sync_playwright


def run():
    directory = Path("Benchmark").resolve()
    url = (directory / "index.html").as_uri()
    with (directory / "categories.csv").open() as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 15
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        for width, height in [(1440, 1080), (390, 844)]:
            errors = []
            page = browser.new_page(viewport={"width": width, "height": height})
            page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
            page.goto(url)
            assert page.locator(".item").count() == 15
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            page.screenshot(path=f"artifacts/benchmark-{width}.png")
            for idx, n in [(1, 10), (2, 5), (0, 15)]:
                page.locator("#filters button").nth(idx).click()
                assert page.locator(".item").count() == n
            page.locator("#sort").select_option("pixel_auroc_224")
            top = max(rows, key=lambda r: float(r["pixel_auroc_224"]))
            assert (
                page.locator(".item .cat").first.get_attribute("href")
                == top["category"] + ".html"
            )
            page.locator("#tip a").click()
            page.wait_for_function("document.querySelector('#status')?.textContent.length>0")
            print(page.url,page.locator("#status").inner_text())
            assert page.locator("#status").inner_text().lower() == "missed"
            page.locator("main small a").click()
            page.locator('a[href="bottle.html#alarms"]').click()
            page.wait_for_function("document.querySelector('#name')?.textContent.length>0")
            assert page.locator("#name").inner_text() == "test/good/006.png"
            if width > 1000:
                for r in rows:
                    page.goto((directory / (r["category"] + ".html")).as_uri())
                    assert page.locator("#pos").inner_text() == "1 / " + r["test"]
                    assert page.locator("#kind option").count() > 2
                    assert page.locator("#photo").evaluate("el=>el.naturalWidth") > 0
                    assert page.locator("#over").evaluate("el=>el.naturalWidth") > 0
            assert not errors, errors
            page.close()
            print(width, "passed")
        browser.close()


if __name__ == "__main__":
    run()
