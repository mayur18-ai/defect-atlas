"""Package a static GitHub Pages build after browser_export.py."""

import sys
import shutil
from pathlib import Path

out = Path(sys.argv[1])
vendor = out / "vendor"
vendor.mkdir(exist_ok=True, parents=True)
modules = Path("browser/node_modules")
for file in (
    "ort.wasm.min.js",
    "ort-wasm-simd-threaded.mjs",
    "ort-wasm-simd-threaded.wasm",
):
    shutil.copyfile(modules / "onnxruntime-web/dist" / file, vendor / file)
shutil.copyfile(modules / "jspdf/dist/jspdf.umd.min.js", vendor / "jspdf.umd.min.js")
shutil.copyfile(modules / "jspdf/LICENSE", vendor / "jspdf-LICENSE.txt")
shutil.copyfile("browser/onnxruntime-LICENSE.txt", vendor / "onnxruntime-LICENSE.txt")
for file in ("runtime.js", "report.js"):
    shutil.copyfile(Path("browser") / file, out / file)
for folder, dest in (("lab-ui", "assets"), ("live-ui", "live"), ("Lab", "lab")):
    shutil.copytree(folder, out / dest, dirs_exist_ok=True)
html = Path("live-ui/index.html").read_text(encoding="utf-8-sig")
html = html.replace('href="/', 'href="./').replace('src="/', 'src="./')
html = html.replace(
    'href="./docs"', 'href="https://github.com/mayur18-ai/defect-atlas"'
).replace("API ↗", "GitHub ↗")
html = html.replace(
    '<script src="./live/live.js">',
    """<script src="./vendor/ort.wasm.min.js"></script>
<script src="./vendor/jspdf.umd.min.js"></script><script src="./report.js"></script>
<script src="./runtime.js"></script><script src="./live/live.js">""",
)
html = html.replace(
    '<div id="still">',
    """<p class="hint">Photos stay in this browser. Samples use saved predictions. Your first photo or camera scan downloads a model (~50 MB per product) and a shared runtime (~15 MB).</p>
<div id="still">""",
)
html = html.replace(
    "For best results,", "This browser demo uses ONNX Runtime Web. For best results,"
)
(out / "index.html").write_text(html, encoding="utf-8")
(out / ".nojekyll").touch()
