from io import BytesIO
from unittest import TestCase

from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfReader

from live import app
from viewer import encode


class ReportTests(TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.image = dict(
            name="sample.png",
            result=dict(
                photo=encode(Image.new("RGB", (448, 448)), "WEBP"),
                maps=encode(Image.new("RGB", (64, 64)), "PNG"),
                inference_ms=55,
                baseline=dict(score=1, cutoff=1),
                patchcore=dict(score=1.3, cutoff=1),
            ),
        )

    def send(self, rows, category="bottle"):
        return self.client.post("/api/report", json=dict(category=category, rows=rows))

    def test_mixed(self):
        skipped = dict(name="broken.png", issue="unreadable")
        stopped = dict(name="left.jpg", issue="cancelled")
        response = self.send([self.image, skipped, stopped, self.image, skipped])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "application/pdf")
        self.assertEqual(response.headers["cache-control"], "no-store")
        reader = PdfReader(BytesIO(response.content))
        self.assertEqual(len(reader.pages), 2)
        text = " ".join(reader.pages[0].extract_text().split())
        self.assertIn("5 Total 2 Review 0 Clear 3 Skipped", text)
        self.assertIn("Baseline Clear 1.000 / 1.000", text)
        self.assertIn("Stopped before", text)
        self.assertIn("05 broken.png", reader.pages[1].extract_text())

    def test_limits(self):
        only = dict(name="missing", issue="failed")
        self.assertEqual(self.send([only] * 25).status_code, 200)
        for rows in (
            [],
            [only] * 26,
            [dict(name="missing")],
            [dict(self.image, issue="failed")],
        ):
            self.assertEqual(self.send(rows).status_code, 422)
        self.assertEqual(self.send([only], "unsupported").status_code, 422)
        self.image["result"]["photo"] = "invalid"
        self.assertEqual(self.send([self.image]).status_code, 422)
