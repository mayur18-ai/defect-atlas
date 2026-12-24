"""Exercise the static site with the real WASM runtime and an actual file input."""

import os
import sys
import threading
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright, expect


@contextmanager
def site(target):
    if target.startswith("https://"):
        yield target
        return
    with ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=target)
    ) as http:
        threading.Thread(target=http.serve_forever, daemon=True).start()
        try:
            yield "http://127.0.0.1:%s/" % http.server_port
        finally:
            http.shutdown()


def run(url):
    base = Path(os.getenv("ATLAS_DATA", "D:/DefectAtlasData")) / "mvtec"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1360, "height": 940})
        page.set_default_timeout(120000)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.on(
            "console",
            lambda m: (
                print(m.type, m.text[:240], flush=True) if m.type == "error" else None
            ),
        )
        page.on(
            "request", lambda r: errors.append(r.method) if r.method != "GET" else None
        )
        page.goto(url)
        expect(page.locator("#results")).to_be_visible(timeout=60000)
        page.screenshot(path="artifacts/public-view.png", full_page=True)
        print(page.locator("#health").inner_text(), flush=True)
        for folder, ref in [("good", 1.41626), ("broken_large", 3.01713)]:
            page.locator("#file").set_input_files(
                base / "bottle/test" / folder / "000.png"
            )
            page.wait_for_function("!busy")
            print(page.locator("#message").text_content(), errors, flush=True)
            scores = page.evaluate("current")
            print(scores, flush=True)
            assert abs(scores["patchcore"]["score"] - ref) < 0.02
            assert (
                scores["baseline"]["flagged"]
                == scores["patchcore"]["flagged"]
                == (folder != "good")
            )
        page.locator("#sampleBatch").click()
        page.wait_for_function("!busy")
        with page.expect_download() as item:
            page.locator("#batchPdf").click()
        item.value.save_as("artifacts/browser-report.pdf")
        assert Path("artifacts/browser-report.pdf").read_bytes().startswith(b"%PDF-")
        assert not errors, errors
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        browser.close()
        print("Browser checks passed")


if __name__ == "__main__":
    with site(sys.argv[1] if len(sys.argv) > 1 else "artifacts/web") as target:
        run(target)
