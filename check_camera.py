"""Test webcam inspection in Chrome using only a synthetic video stream."""

import base64
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

URL = "http://127.0.0.1:8765/"
MOCK = """
  window.testDevice = {mode:'ok', calls:0};
  navigator.mediaDevices.getUserMedia = async options => {
    const device = window.testDevice;
    device.calls++;
    if (options.audio !== false) throw Error("Unexpected audio");
    if (device.mode === "denied") throw new DOMException("Denied", "NotAllowedError");
    if (device.mode === "wait") await new Promise(r => device.grant = r);
    const mock = document.createElement("canvas");
    mock.width = 960;
    mock.height = 720;
    const ctx = mock.getContext('2d');
    device.show = async url => {
      const im = new Image();
      im.src = url;
      await im.decode();
      ctx.fillStyle = 'red';
      ctx.fillRect(0,0,960,720);
      ctx.drawImage(im,120,0,720,720);
    };
    await device.show(device.first);
    const stream = mock.captureStream(10);
    device.track = stream.getVideoTracks()[0];
    return stream;
  };
"""


def data(folder):
    root = Path(os.getenv("ATLAS_DATA", "D:/DefectAtlasData")) / "mvtec/bottle/test"
    raw = (root / folder / "000.png").read_bytes()
    return "data:image/png;base64," + base64.b64encode(raw).decode()


def run():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome", headless=True, args=["--use-fake-device-for-media-stream"]
        )
        for width, height in [(1360, 960), (390, 844)]:
            page = browser.new_page(viewport={"width": width, "height": height})
            page.add_init_script(MOCK)
            errors = []
            page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
            page.goto(URL)
            page.set_default_timeout(10000)
            button = page.locator("#toggleCamera")
            expect(button).to_be_enabled()
            assert page.evaluate("testDevice.calls") == 0
            page.evaluate("img => testDevice.first=img", data("good"))
            page.evaluate("testDevice.mode='denied'")
            button.click()
            expect(page.locator("#cameraError")).to_contain_text("blocked")
            expect(page.locator("#source")).to_contain_text("Defect sample")
            page.evaluate("testDevice.mode='wait'")
            button.click()
            expect(button).to_have_text("Cancel")
            button.click()
            page.evaluate("testDevice.grant()")
            page.wait_for_function("testDevice.track?.readyState==='ended'")
            page.evaluate("testDevice.mode='ok'")
            button.click()
            expect(page.locator("#source")).to_contain_text("Camera frame")
            expect(page.locator("#decision")).to_have_text("No defect flagged")
            expect(page.locator("#category")).to_be_disabled()
            page.wait_for_function(
                "parseInt(document.querySelector('#count').textContent)>=2"
            )
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            page.evaluate("img => testDevice.show(img)", data("broken_large"))
            expect(page.locator("#decision")).to_have_text("Possible defect")
            expect(page.locator("#cameraDecision")).to_have_text("Possible defect")
            page.screenshot(path=f"artifacts/camera-{width}.png", full_page=True)
            page.locator("#models button").last.click()
            page.locator("[data-view='heat']").click()
            page.wait_for_function(
                "n=>parseInt(document.querySelector('#count').textContent)>n",
                arg=int(page.locator("#count").inner_text().split()[0]),
            )
            expect(page.locator("#modelname")).to_contain_text("Baseline")
            expect(page.locator("[data-view='heat']")).to_have_attribute(
                "aria-pressed", "true"
            )
            button.click()
            assert page.evaluate("testDevice.track.readyState") == "ended"
            expect(page.locator("#category")).to_be_enabled()
            expect(page.locator("#source")).to_contain_text("Camera frame")
            page.locator("#normal").click()
            expect(page.locator("#source")).to_contain_text("Normal sample")
            page.route(
                "**/api/predict",
                lambda route: route.fulfill(
                    status=503, json={"detail": "Server unavailable."}
                ),
                times=1,
            )
            button.click()
            expect(page.locator("#cameraError")).to_contain_text("Server unavailable")
            assert page.evaluate("testDevice.track.readyState") == "ended"
            button.click()
            expect(page.locator("#source")).to_contain_text("Camera frame")
            page.evaluate("""() => {
                Object.defineProperty(document, 'hidden', {value:true,configurable:true});
                document.dispatchEvent(new Event('visibilitychange'));
            }""")
            expect(page.locator("#cameraError")).to_contain_text("left the tab")
            assert page.evaluate("testDevice.track.readyState") == "ended"
            assert not errors, errors
            print(width, "camera checks passed")
            page.close()
        browser.close()


if __name__ == "__main__":
    run()
