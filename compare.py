"""Paired audit of all predictions. Exports lazy-loaded data for the offline lab."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image
from sklearn.metrics import average_precision_score, roc_auc_score

from atlas import cutoff, mask
from benchmark import table
from patchcore import BASE, CATEGORIES, OUT
from viewer import encode

REPORT = Path("reports/comparison")
LABELS = [
    "Both missed",
    "Recovered",
    "Regression",
    "Both detected",
    "Both cleared",
    "New false alarm",
    "Resolved alarm",
    "Both flagged",
]


def label(y, b, p):
    return LABELS[(0 if y else 4) + 2 * int(b) + int(p)]


def metrics(folder):
    with (folder / "predictions.csv").open() as stream:
        pred = list(csv.DictReader(stream))
    return (
        json.loads((folder / "metrics.json").read_text()),
        json.loads((folder / "split.json").read_text()),
        pred,
    )


def audit(data, cat, site=None):
    a, sa, old = metrics(BASE / cat)
    b, sb, new = metrics(OUT / cat)
    assert sa["fit"] == sb["fit"] and list(sa["calibration"]) == list(sb["calibration"])
    assert set(sa["fit"]).isdisjoint(sa["calibration"])
    assert (
        [r["file"] for r in old]
        == [r["file"] for r in new]
        == [
            p.relative_to(data / cat).as_posix()
            for p in sorted((data / cat / "test").glob("*/*.png"))
        ]
    )
    for m, s, p in [(a, sa, old), (b, sb, new)]:
        assert m["threshold"] == cutoff(list(s["calibration"].values()))
        assert np.isclose(
            m["image_auroc"],
            roc_auc_score(
                [int(r["actual"]) for r in p], [float(r["score"]) for r in p]
            ),
        )
        assert np.isclose(
            m["image_ap"],
            average_precision_score(
                [int(r["actual"]) for r in p], [float(r["score"]) for r in p]
            ),
        )
    hm = [np.load(path / cat / "heatmaps.npz")["maps"] for path in (BASE, OUT)]
    # Common per-model map reference from calibration heatmaps is unavailable.
    # Normalize each display to its own spatial range. Never use for decisions.
    cases = []
    media = {}
    for i, (x, z) in enumerate(zip(old, new, strict=True)):
        path = data / cat / x["file"]
        y = int(x["actual"])
        assert (
            z["actual"] == x["actual"]
            and z["defect"] == x["defect"] == path.parent.name
        )
        f, g = int(x["flagged"]), int(z["flagged"])
        assert f == (float(x["score"]) > a["threshold"]) and g == (
            float(z["score"]) > b["threshold"]
        )
        gt = mask(path)
        assert y == gt.any()
        item = {
            "category": cat,
            "file": x["file"],
            "defect": x["defect"],
            "actual": y,
            "outcome": label(y, f, g),
            "baseline": float(x["score"]),
            "patchcore": float(z["score"]),
            "baseline_cutoff": a["threshold"],
            "patchcore_cutoff": b["threshold"],
            "mask_percent": round(100 * float(gt.mean()), 4),
        }
        for k, h in zip(["baseline", "patchcore"], hm):
            item[k + "_peak_inside"] = int(gt.flat[h[i].argmax()]) if y else None
        cases.append(item)
        if site:
            with Image.open(path) as im:
                photo = encode(
                    im.convert("RGB").resize((256, 256), Image.Resampling.LANCZOS),
                    "WEBP",
                )
            fields = []
            for h in hm:
                m = h[i]
                u = (m - m.min()) / max(float(np.ptp(m)), 1e-8)
                fields.append(
                    np.array(
                        Image.fromarray((u * 255).astype(np.uint8)).resize(
                            (64, 64), Image.Resampling.BILINEAR
                        )
                    )
                )
            fields.append(
                np.asarray(
                    Image.fromarray(gt.astype("uint8") * 255).resize(
                        (64, 64), Image.Resampling.BOX
                    )
                )
            )
            media[item["file"]] = [
                photo,
                encode(Image.fromarray(np.stack(fields, -1)), "PNG"),
            ]
    if site:
        (site / (cat + ".js")).write_text(
            "loadCategory("
            + json.dumps(cat)
            + ","
            + json.dumps(media, separators=(",", ":"))
            + ");"
        )
    stats = {"category": cat}
    for k in (
        "image_auroc",
        "image_ap",
        "pixel_auroc_224",
        "tp",
        "fn",
        "tn",
        "fp",
        "normal",
        "anomalous",
        "threshold",
    ):
        stats["base_" + k] = a[k]
        stats["pc_" + k] = b[k]
    for k in LABELS:
        stats[k] = sum(r["outcome"] == k for r in cases)
    assert stats["Both missed"] + stats["Recovered"] == a["fn"]
    assert stats["Both missed"] + stats["Regression"] == b["fn"]
    return stats, cases


def report(data, site):
    categories = []
    rows = []
    for cat in CATEGORIES:
        s, r = audit(data, cat)
        categories.append(s)
        rows.extend(r)
    summary = {}
    for model in ("base", "pc"):
        totals = {
            k: sum(s[model + "_" + k] for s in categories)
            for k in ("tp", "fp", "tn", "fn")
        }
        for key in ("image_auroc", "pixel_auroc_224", "image_ap"):
            totals[key] = float(np.mean([s[model + "_" + key] for s in categories]))
        summary[model] = totals
    assert len(rows) == 1725 and summary["base"]["fn"] == 499
    misses = [r for r in rows if r["outcome"] in ("Both missed", "Recovered")]
    assert len(misses) == 499
    summary["transitions"] = {l: sum(c[l] for c in categories) for l in LABELS}
    details = []
    for cat, d in sorted({(r["category"], r["defect"]) for r in rows if r["actual"]}):
        group = [r for r in rows if r["category"] == cat and r["defect"] == d]
        details.append(
            {
                "category": cat,
                "defect": d,
                "images": len(group),
                **{l: sum(r["outcome"] == l for r in group) for l in LABELS[:4]},
            }
        )
    size = []
    for start, end in [(0, 1), (1, 5), (5, 101)]:
        group = [r for r in misses if start <= r["mask_percent"] < end]
        size.append(
            {
                "min_percent": start,
                "max_exclusive": end,
                "baseline_misses": len(group),
                "recovered": sum(r["outcome"] == "Recovered" for r in group),
                "baseline_peak_inside": sum(r["baseline_peak_inside"] for r in group),
                "patchcore_peak_inside": sum(r["patchcore_peak_inside"] for r in group),
            }
        )
    REPORT.mkdir(exist_ok=True, parents=True)
    for fname, values in [
        ("cases", rows),
        ("misses", misses),
        ("categories", categories),
        ("defects", details),
        ("size", size),
    ]:
        table(REPORT / (fname + ".csv"), values)
    (REPORT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary))
    if site:
        (site / "results.js").write_text(
            "const ATLAS="
            + json.dumps(
                dict(summary=summary, categories=categories, rows=rows, sizes=size),
                separators=(",", ":"),
            )
            + ";"
        )
        for name in ["misses.csv", "categories.csv", "cases.csv"]:
            (site / name).write_bytes((REPORT / name).read_bytes())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--site", type=Path)
    ap.add_argument("--assets", nargs="+", choices=CATEGORIES)
    args = ap.parse_args()
    if args.site:
        args.site.mkdir(parents=True, exist_ok=True)
    if args.assets:
        for cat in args.assets:
            audit(args.root / "mvtec", cat, args.site)
    else:
        report(args.root / "mvtec", args.site)
