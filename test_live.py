"""Run the model parity checks when the local benchmark and checkpoints exist."""

import csv
from io import BytesIO
from unittest import TestCase, skipUnless

from fastapi.testclient import TestClient
from PIL import Image

import live

client = TestClient(live.app)


def upload(image, category="bottle"):
    return client.post(
        "/api/predict",
        data={"category": category},
        files={"file": ("test.png", image, "image/png")},
    )


class UploadTests(TestCase):
    def test_invalid(self):
        self.assertEqual(upload(b"bad", "../").status_code, 422)
        self.assertEqual(upload(b"x" * (live.LIMIT + 1)).status_code, 413)
        for value in [b"", b"bad", b"\x89PNG\r\n\x1a\njunk"]:
            with self.assertRaises(live.HTTPException) as err:
                live.decode(BytesIO(value))
            self.assertEqual(err.exception.status_code, 415)

    def test_orientation(self):
        im = Image.new("RGB", (100, 50))
        exif = im.getexif()
        exif[274] = 6
        buf = BytesIO()
        im.save(buf, "JPEG", exif=exif)
        result = live.decode(buf)
        self.assertEqual(result.size, (50, 100))
        self.assertFalse(result.info)

    def test_at_cutoff(self):
        self.assertFalse(live.decision(1.25, {"threshold": 1.25})["flagged"])


@skipUnless(
    live.available("bottle") and (live.DATA / "mvtec").exists(),
    "requires trained models and MVTec AD",
)
class PredictionTests(TestCase):
    def test_all_categories(self):
        self.assertEqual(
            client.get("/api/health").json()["categories"], live.CATEGORIES
        )
        with (live.ROOT / "reports/comparison/cases.csv").open(
            encoding="utf-8-sig"
        ) as f:
            rows = list(csv.DictReader(f))
        for cat in live.CATEGORIES:
            for label in ("0", "1"):
                with self.subTest(category=cat, actual=label):
                    row = next(
                        r for r in rows if r["category"] == cat and r["actual"] == label
                    )
                    path = live.DATA / "mvtec" / cat / row["file"]
                    response = upload(path.read_bytes(), cat)
                    self.assertEqual(response.status_code, 200, response.text[:150])
                    self.assertEqual(response.headers["cache-control"], "no-store")
                    payload = response.json()
                    self.assertTrue(
                        payload["maps"].startswith("data:image/png;base64,")
                    )
                    for name in ("baseline", "patchcore"):
                        result = payload[name]
                        self.assertAlmostEqual(
                            result["score"], float(row[name]), delta=0.001
                        )
                        self.assertEqual(result["cutoff"], float(row[name + "_cutoff"]))
                        self.assertEqual(
                            result["flagged"], float(row[name]) > result["cutoff"]
                        )

    def test_invalid_bytes(self):
        self.assertEqual(upload(b"not a photo").status_code, 415)
