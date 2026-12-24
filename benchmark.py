"""Validate saved runs, export metrics and build an offline multi-category report."""

import argparse
import csv
import json
from pathlib import Path
from statistics import mean

import numpy as np
from PIL import Image
from sklearn.metrics import average_precision_score, roc_auc_score

from download import CATEGORIES
from viewer import build, encode

RUN = Path("artifacts/benchmark")
SITE = Path("Benchmark")
REPORTS = Path("reports")


def table(path, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def verify(data, category):
    directory = RUN / category
    s = json.loads((directory / "metrics.json").read_text())
    split = json.loads((directory / "split.json").read_text())
    fit, cal = set(split["fit"]), set(split["calibration"])
    assert s["category"] == category
    assert len(fit) == s["fit"] and len(cal) == s["calibration"]
    assert fit.isdisjoint(cal) and fit | cal == {
        p.name for p in (data / "train/good").glob("*.png")
    }
    assert (
        sorted(split["calibration"].values())[int(np.ceil(0.95 * (len(cal) + 1))) - 1]
        == s["threshold"]
    )
    with (directory / "predictions.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert [data / r["file"] for r in rows] == sorted((data / "test").glob("*/*.png"))
    truth = np.array([r["defect"] != "good" for r in rows])
    scores = np.array([float(r["score"]) for r in rows], dtype=np.float32)
    flags = scores > s["threshold"]
    assert np.isfinite(scores).all()
    assert np.array_equal(flags, [int(r["flagged"]) for r in rows])
    assert np.array_equal(truth, [int(r["actual"]) for r in rows])
    assert [s["tn"], s["fp"], s["fn"], s["tp"]] == np.bincount(
        truth * 2 + flags, minlength=4
    ).tolist()
    assert s["normal"] == int((~truth).sum()) and s["anomalous"] == sum(truth)
    assert len(rows) == s["test"]
    assert abs(roc_auc_score(truth, scores) - s["image_auroc"]) < 1e-9
    assert abs(average_precision_score(truth, scores) - s["image_ap"]) < 1e-9
    assert 0 <= s["pixel_auroc_224"] <= 1
    s.update(recall=s["tp"] / s["anomalous"], false_alarm_rate=s["fp"] / s["normal"])
    return s, [dict(category=category, **r) for r in rows]


def summarize(data):
    summaries, cases = [], []
    for cat in CATEGORIES:
        s, rows = verify(data / cat, cat)
        summaries.append(s)
        cases.extend(rows)
    totals = {
        k: sum(s[k] for s in summaries)
        for k in (
            "fit",
            "calibration",
            "test",
            "normal",
            "anomalous",
            "tn",
            "fp",
            "fn",
            "tp",
        )
    }
    assert totals["fit"] + totals["calibration"] == 3629
    assert (
        totals["test"] == 1725
        and totals["anomalous"] == 1258
        and totals["normal"] == 467
    )
    macro = {
        k: mean(s[k] for s in summaries)
        for k in (
            "image_auroc",
            "image_ap",
            "pixel_auroc_224",
            "recall",
            "false_alarm_rate",
        )
    }
    total = {
        "counts": totals,
        "macro": macro,
        "pooled_recall": totals["tp"] / totals["anomalous"],
        "pooled_false_alarm_rate": totals["fp"] / totals["normal"],
    }
    REPORTS.mkdir(exist_ok=True)
    table(REPORTS / "categories.csv", summaries)
    table(REPORTS / "predictions.csv", cases)
    by_defect = []
    for cat in CATEGORIES:
        subset = [r for r in cases if r["category"] == cat and int(r["actual"])]
        for label in sorted({r["defect"] for r in subset}):
            values = [int(r["flagged"]) for r in subset if r["defect"] == label]
            by_defect.append(
                {
                    "category": cat,
                    "defect": label,
                    "total": len(values),
                    "found": sum(values),
                    "missed": values.count(0),
                    "recall": mean(values),
                }
            )
    table(REPORTS / "defects.csv", by_defect)
    (REPORTS / "benchmark.json").write_text(json.dumps(total, indent=2) + "\n")
    print(json.dumps(total, indent=2))
    return summaries, total


def overview(data):
    summaries, total = summarize(data)
    SITE.mkdir(exist_ok=True)
    for s in summaries:
        cat = s["category"]
        path = SITE / (cat + ".html")
        if not path.exists():
            raise FileNotFoundError(path)
        with Image.open(data / cat / "test/good/000.png") as im:
            s["thumb"] = encode(
                im.convert("RGB").resize((100, 100), Image.Resampling.LANCZOS), "WEBP"
            )
    html = Path("benchmark.template.html").read_text(encoding="utf-8-sig")
    (SITE / "index.html").write_text(
        html.replace("__DATA__", json.dumps(dict(results=summaries, **total))),
        encoding="utf-8",
    )
    (SITE / "categories.csv").write_bytes((REPORTS / "categories.csv").read_bytes())


def pages(data, cats):
    SITE.mkdir(exist_ok=True)
    for cat in cats:
        verify(data / cat, cat)
        build(data / cat, RUN / cat, SITE / (cat + ".html"), overview=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--pages", nargs="+", choices=CATEGORIES)
    ap.add_argument("--overview-only", action="store_true")
    opts = ap.parse_args()
    data = opts.root / "mvtec"
    if not opts.overview_only:
        pages(data, opts.pages or CATEGORIES)
    if not opts.pages:
        overview(data)
