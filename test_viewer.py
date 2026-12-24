"""Optional browser smoke test. Run with Playwright and Chrome installed."""

from pathlib import Path


def run():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        for width, height in [(1380, 1030), (390, 844)]:
            page = browser.new_page(viewport={"width": width, "height": height})
            errors = []
            page.on("pageerror", lambda err, errors=errors: errors.append(str(err)))
            page.goto(Path("Defect-Atlas.html").resolve().as_uri())
            page.wait_for_function('document.getElementById("over").naturalWidth>0')
            assert page.locator("#pos").inner_text() == "1 / 83"
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            page.screenshot(path=f"artifacts/review-{width}.png")
            page.locator("#next").click()
            assert page.locator("#pos").inner_text() == "2 / 83"
            page.get_by_role("button", name="False alarm · 1").click()
            assert page.locator("#name").inner_text() == "test/good/006.png"
            assert not page.locator("#truth").is_visible()
            page.locator("#kind").select_option("contamination")
            assert page.locator("#pos").inner_text() == "1 / 21"
            page.locator("#prev").click()
            assert page.locator("#pos").inner_text() == "21 / 21"
            assert page.locator("#truth").is_visible()
            page.locator("#alpha").fill("0")
            assert page.locator("#over").evaluate("el=>el.style.opacity") == "0"
            assert not errors, errors
            print(width, "passed")
            page.close()
        browser.close()


if __name__ == "__main__":
    run()
