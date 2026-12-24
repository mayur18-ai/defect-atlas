"""Build an offline, self-contained review of a category test set."""

import base64
import csv
import json
import sys
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image


def encode(image, fmt):
    buf = BytesIO()
    image.save(buf, fmt, quality=90)
    return (
        "data:image/"
        + fmt.lower()
        + ";base64,"
        + base64.b64encode(buf.getvalue()).decode()
    )


def build(folder, result, output, overview=False):
    stats = json.loads((result / "metrics.json").read_text())
    with (result / "predictions.csv").open() as f:
        rows = list(csv.DictReader(f))
    maps = np.load(result / "heatmaps.npz")["maps"]
    assert len(maps) == len(rows) == stats["test"]
    for r, heat in zip(rows, maps):
        path = folder / r["file"]
        r["score"] = float(r["score"])
        assert np.isclose(heat.max(), r["score"])
        with Image.open(path) as img:
            r["photo"] = encode(
                img.convert("RGB").resize((448, 448), Image.Resampling.LANCZOS), "WEBP"
            )
        if r["defect"] != "good":
            with Image.open(
                folder / "ground_truth" / r["defect"] / (path.stem + "_mask.png")
            ) as mask:
                r["mask"] = encode(
                    mask.convert("L").resize((448, 448), Image.Resampling.NEAREST),
                    "PNG",
                )
        # The colors represent fixed multiples of the calibration threshold.
        scale = np.array([0, 0.55, 0.85, 1, 1.5, 2, 2.8]) * stats["threshold"]
        colors = np.array(
            [
                [9, 17, 38],
                [22, 41, 76],
                [35, 95, 130],
                [18, 173, 166],
                [246, 200, 76],
                [255, 105, 57],
                [237, 52, 46],
            ]
        )
        rgb = np.stack([np.interp(heat, scale, c) for c in colors.T], axis=-1)
        r["heat"] = encode(Image.fromarray(rgb.astype("uint8")), "PNG")
    html = (
        Path(__file__).with_name("viewer.template.html").read_text(encoding="utf-8-sig")
    )
    html = html.replace(
        "__CATEGORY__", stats["category"].replace("_", " ").capitalize()
    )
    if overview:
        html = html.replace(
            "<!--overview-->",
            '<a href="index.html">← All categories</a> &nbsp; / &nbsp; ',
        )
    output.write_text(
        html.replace("__PAYLOAD__", json.dumps({"rows": rows, "stats": stats})),
        encoding="utf-8",
    )
    print(output, output.stat().st_size)


if __name__ == "__main__":
    build(
        Path(sys.argv[1]) / "mvtec/bottle",
        Path("artifacts/bottle"),
        Path("Defect-Atlas.html"),
    )
