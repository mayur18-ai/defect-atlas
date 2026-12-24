"""Smoke test the built Linux container, including both models and report export."""

import json
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:8765"


def fetch(path, data=None):
    req = Request(BASE + path, data=data, headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=45) as response:
        return response.read()


health = json.loads(fetch("/api/health"))
assert len(health["categories"]) == 15 and health["lab"]
assert b"Live inspection" in fetch("/")
assert b"Inspection lab" in fetch("/lab/")
rows = []
for category in health["categories"]:
    for kind in ("normal", "defect"):
        data = json.loads(fetch(f"/api/example/{category}/{kind}"))
        assert data["category"] == category
        assert data["maps"].startswith("data:image/png")
        if category == "bottle":
            assert all(
                data[model]["flagged"] == (kind == "defect")
                for model in ["patchcore", "baseline"]
            )
            rows.append({"name": kind, "result": data})
    print("Checked", category)
pdf = fetch("/api/report", json.dumps(dict(category="bottle", rows=rows)).encode())
assert pdf.startswith(b"%PDF-") and len(pdf) > 10000
print("All 30 predictions and the report passed.")
