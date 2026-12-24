"""Integration checks for all saved detectors and their test predictions."""

import csv
import json
import os
import unittest
from pathlib import Path

import numpy as np
import torch

from atlas import CATEGORIES, backbone, score
from benchmark import RUN, verify


@unittest.skipUnless(os.getenv("ATLAS_ROOT"), "Set ATLAS_ROOT to the MVTec AD cache")
class BenchmarkTest(unittest.TestCase):
    def test_replay(self):
        torch.set_num_threads(4)
        base = Path(os.environ["ATLAS_ROOT"])
        net = backbone(base)
        for cat in CATEGORIES:
            with self.subTest(category=cat):
                folder = base / "mvtec" / cat
                s, rows = verify(folder, cat)
                model = torch.load(
                    RUN / cat / "model.pt", weights_only=True, map_location="cpu"
                )
                self.assertEqual(model["threshold"], s["threshold"])
                self.assertEqual(model["category"], cat)
                # Choose one representative per observed confusion-matrix cell.
                samples = {(r["actual"], r["flagged"]): r for r in rows}
                paths = [folder / r["file"] for r in samples.values()]
                for r, heat in zip(
                    samples.values(), score(net, paths, model), strict=True
                ):
                    self.assertAlmostEqual(heat.max(), float(r["score"]), delta=0.001)
                    self.assertEqual(
                        int(heat.max() > s["threshold"]), int(r["flagged"])
                    )
                maps = np.load(RUN / cat / "heatmaps.npz")["maps"]
                self.assertEqual(maps.shape, (s["test"], 224, 224))
                np.testing.assert_allclose(
                    maps.max((1, 2)), [float(r["score"]) for r in rows]
                )

    def test_counts(self):
        s = json.loads(Path("reports/benchmark.json").read_text())
        with Path("reports/predictions.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len({(r["category"], r["file"]) for r in rows}), 1725)
        self.assertEqual(
            s["counts"]["fn"],
            sum(r["actual"] == "1" and r["flagged"] == "0" for r in rows),
        )
        self.assertEqual(
            s["counts"]["fp"],
            sum(r["actual"] == "0" and r["flagged"] == "1" for r in rows),
        )


if __name__ == "__main__":
    unittest.main()
