"""Build a local PDF from completed inspections without running inference again."""

import base64
from datetime import datetime
from io import BytesIO
from math import ceil
from pathlib import Path
from typing import Literal

import numpy as np
import reportlab
from PIL import Image
from pydantic import BaseModel, Field, FiniteFloat, field_validator
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from download import CATEGORIES

FONT_DIR = Path(reportlab.__file__).parent / "fonts"
for name, filename in [("Body", "Vera.ttf"), ("Bold", "VeraBd.ttf")]:
    pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / filename)))

INK, MUTED, GREEN, AMBER = "#132e30", "#455d62", "#007153", "#a43f12"
PALETTE = np.array(
    [
        [29, 43, 94],
        [19, 105, 164],
        [21, 191, 209],
        [47, 232, 172],
        [255, 225, 85],
        [255, 111, 44],
        [255, 44, 100],
    ]
)
COLORS = np.stack(
    [
        np.interp(np.arange(256), np.linspace(0, 255, 7), channel)
        for channel in PALETTE.T
    ],
    axis=1,
).astype("uint8")


class Score(BaseModel):
    score: FiniteFloat = Field(ge=0, le=99999)
    cutoff: FiniteFloat = Field(ge=0, le=99999)

    @property
    def flagged(self):
        return self.score > self.cutoff


class Reading(BaseModel):
    baseline: Score
    patchcore: Score
    inference_ms: int = Field(ge=0, le=9999999)
    photo: str = Field(max_length=400000)
    maps: str = Field(max_length=20000)

    @property
    def review(self):
        return self.baseline.flagged or self.patchcore.flagged


class Entry(BaseModel):
    name: str = Field(min_length=1, max_length=512)
    result: Reading | None = None
    issue: Literal["unreadable", "oversize", "cancelled", "failed"] | None = None


class Report(BaseModel):
    category: str
    rows: list[Entry] = Field(min_length=1, max_length=25)

    @field_validator("category")
    @classmethod
    def known(cls, value):
        if value not in CATEGORIES:
            raise ValueError("Unknown product category")
        return value

    @field_validator("rows")
    @classmethod
    def complete(cls, rows):
        if any((row.result is None) == (row.issue is None) for row in rows):
            raise ValueError(
                "Include either a result or a reason for skipping each file."
            )
        return rows


def picture(src, fmt, side):
    prefix = f"data:image/{fmt.lower()};base64,"
    if not src.startswith(prefix):
        raise ValueError("Unexpected image type")
    raw = base64.b64decode(src[len(prefix) :], validate=True)
    with Image.open(BytesIO(raw), formats=[fmt]) as im:
        if im.size != (side, side) or getattr(im, "is_animated", False):
            raise ValueError("Unexpected image size")
        return im.convert("RGB")


def previews(result):
    photo = picture(result.photo, "WEBP", 448).resize((256, 256))
    maps = picture(result.maps, "PNG", 64)
    yield photo
    for component in ["G", "R"]:
        values = np.asarray(
            maps.getchannel(component).resize(photo.size, Image.Resampling.BILINEAR)
        )
        tint = Image.fromarray(COLORS[values])
        opacity = Image.fromarray(np.minimum(235, 90 + values * 0.76).astype("uint8"))
        yield Image.composite(tint, photo, opacity)


def build_pdf(report):
    output = BytesIO()
    c = Canvas(output, pagesize=A4, pageCompression=1)
    width, height = A4
    c.setTitle("Defect Atlas | Inspection report")
    c.setAuthor("Defect Atlas")
    date = datetime.now().astimezone().strftime("%d %b %Y   %H:%M %z")
    rows = report.rows
    total = len(rows)
    processed = sum(bool(r.result) for r in rows)
    review = sum(r.result.review for r in rows if r.result)
    pages = ceil(total / 4)
    category = report.category.replace("_", " ").title()

    def text(x, y, value, size=10, color=INK, bold=False, right=False, limit=None):
        font = "Bold" if bold else "Body"
        value = " ".join(str(value).split())
        if limit and pdfmetrics.stringWidth(value, font, size) > limit:
            tail = value[-10:]
            value = value[:-10]
            while (
                value
                and pdfmetrics.stringWidth(value + "..." + tail, font, size) > limit
            ):
                value = value[:-1]
            value = value + "..." + tail
        c.setFillColor(HexColor(color))
        c.setFont(font, size)
        (c.drawRightString if right else c.drawString)(x, height - y, value)

    def box(x, y, w, h, color, radius=0):
        c.setFillColor(HexColor(color))
        c.roundRect(x, height - y - h, w, h, radius, fill=1, stroke=0)

    def images(result, x, y, side):
        for j, (image, label) in enumerate(
            zip(previews(result), ["Input", "PatchCore", "Baseline"])
        ):
            pos = x + j * (side + 10)
            c.drawImage(ImageReader(image), pos, height - y - side, side, side)
            text(pos, y + side + 13, label, 8.5, MUTED)

    for page in range(pages):
        box(0, 0, width, 99, INK)
        text(32, 30, "DEFECT ATLAS     /     VISUAL INSPECTION", 9, "#8bf3c5", True)
        text(width - 32, 30, date, 9, "#e2f4ef", right=True)
        text(32, 73, "Inspection report", 25, "#ffffff", True)
        text(width - 32, 72, category, 15, "#ffffff", True, True)
        for j, (label, n, color) in enumerate(
            [
                ("Total", total, INK),
                ("Review", review, AMBER),
                ("Clear", processed - review, GREEN),
                ("Skipped", total - processed, MUTED),
            ]
        ):
            left = 32 + j * 134
            box(left, 116, 128, 49, "#eff4f2", 6)
            text(left + 11, 147, n, 18, color, True)
            text(left + 117, 145, label, 10, color, True, True)
        for k, row in enumerate(rows[page * 4 : page * 4 + 4]):
            y = 190 + k * 132
            res = row.result
            status, color = (
                ("Skipped", MUTED)
                if not res
                else (("Review", AMBER) if res.review else ("Clear", GREEN))
            )
            text(32, y + 5, f"{page * 4 + k + 1:02}", 10, GREEN, True)
            text(57, y + 5, row.name, 11, INK, True, limit=414)
            text(width - 32, y + 5, status, 11, color, True, True)
            if not res:
                message = {
                    "cancelled": "Stopped before inspection finished.",
                    "unreadable": "Unsupported or unreadable image. Check the file and try again.",
                    "oversize": "Image exceeds the upload or pixel limit. Reduce its size and try again.",
                    "failed": "Inspection failed. Check the local service and retry.",
                }
                text(57, y + 41, message[row.issue], 10, MUTED)
            else:
                single = total == 1
                images(res, 32, y + 21, 165 if single else 76)
                x = 32 if single else 300
                z = y + 250 if single else y + 34
                text(x, z, "Model", 9, MUTED, True)
                text(width - 32, z, "Score / cutoff", 9, MUTED, True, True)
                for i, (label, model) in enumerate(
                    [("PatchCore", res.patchcore), ("Baseline", res.baseline)]
                ):
                    line = z + (i + 1) * (37 if single else 21)
                    text(x, line, label, 10, INK, True)
                    text(
                        x + (145 if single else 77),
                        line,
                        "Review" if model.flagged else "Clear",
                        9,
                        AMBER if model.flagged else GREEN,
                    )
                    text(
                        width - 32,
                        line,
                        f"{model.score:.3f} / {model.cutoff:.3f}",
                        9,
                        INK,
                        right=True,
                    )
                text(
                    x,
                    z + (110 if single else 65),
                    f"Processing time    {res.inference_ms} ms",
                    9,
                    MUTED,
                )
            box(32, y + (390 if total == 1 else 119), width - 64, 0.7, "#d8e4df")
        box(32, 716, width - 64, 77, "#eff5f3", 6)
        text(44, 735, "Reading the results", 10, INK, True)
        text(
            44,
            752,
            "Review if either score exceeds its cutoff. Both models must clear a file for a clear result.",
            9,
        )
        text(
            44,
            767,
            "Warm colors highlight unusual regions relative to each image. Scores are rounded for display.",
            9,
        )
        text(
            44,
            782,
            "Check flagged items manually. A clear result can still miss a defect.",
            9,
        )
        text(
            32,
            819,
            "Models and samples use MVTec AD   /   © 2019 MVTec Software GmbH   /   CC BY-NC-SA 4.0",
            8,
            MUTED,
        )
        text(width - 32, 819, f"{page + 1} / {pages}", 9, INK, True, True)
        c.showPage()
    c.save()
    return output.getvalue()
