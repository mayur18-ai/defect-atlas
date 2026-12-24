import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def run(url):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        for width, height in [(1360, 960), (390, 844)]:
            page = browser.new_page(viewport={"width": width, "height": height})
            errors = []
            page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
            page.set_default_timeout(10000)
            page.goto(url)
            page.wait_for_selector("#loading", state="hidden")
            page.wait_for_selector("#film button")
            page.screenshot(path=f"artifacts/lab-{width}.png")
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            first = page.locator("#surface").screenshot()
            page.locator("#surface").press("ArrowRight")
            page.wait_for_function("document.getElementById('surface').width>0")
            assert page.locator("#surface").screenshot() != first
            page.locator("#models button").first.click()
            assert "Baseline" in page.locator("#modelname").inner_text().title()
            page.locator("#outline").check()
            page.locator('[data-view="heat"]').click()
            page.locator("#next").click()
            page.locator("#loading").wait_for(state="hidden")
            page.locator('[data-page="bench"]').click()
            assert page.locator("#ranking tr").count() == 15
            page.locator("#sort").select_option("loss")
            page.locator('[data-page="audit"]').click()
            page.locator(
                '#errors button[data-cat="cable"][data-group="Recovered"]'
            ).click()
            page.wait_for_selector("#film button")
            assert page.locator("#film button").count() == 52
            page.wait_for_selector("#loading", state="hidden")
            assert page.locator("#tag").text_content() == "Recovered"
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            if width > 1000:
                for c in page.locator("#category option").evaluate_all(
                    "els=>els.map(e=>e.value)"
                ):
                    page.locator("#category").select_option(c)
                    page.wait_for_selector("#film button")
                    page.wait_for_selector("#loading", state="hidden")
                    assert page.locator("#original").evaluate(
                        "el=>el.naturalWidth"
                    ) in (144, 256)
            assert not errors, errors
            print(width, "passed", flush=True)
            page.close()
        browser.close()


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else Path("Lab/index.html").resolve().as_uri())
