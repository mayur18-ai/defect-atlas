import csv
import json
import os
import unittest
from pathlib import Path

import numpy as np
import torch

from atlas import backbone, counts, cutoff, mask, score, split


class Tests(unittest.TestCase):
    def test_holdout(self):
        for n in [60, 209, 391]:
            paths = list(range(n))
            fit, cal = split(paths)
            self.assertGreaterEqual(len(cal), 19)
            self.assertEqual(len(set(fit) | set(cal)), n)
            self.assertFalse(set(fit) & set(cal))
            self.assertEqual((fit, cal), split(paths))

    def test_calibration(self):
        self.assertEqual(cutoff(np.arange(42)), 40)
        self.assertEqual(cutoff(np.arange(19)), 18)
        with self.assertRaises(ValueError):
            cutoff(np.arange(18))

    def test_counts(self):
        self.assertEqual(
            counts(np.array([True, True, False]), np.array([1, 0, 0])),
            {"tp": 1, "tn": 1, "fp": 0, "fn": 1},
        )

    @unittest.skipUnless(os.getenv("ATLAS_ROOT"), "Set ATLAS_ROOT for dataset test")
    def test_saved_model(self):
        root = Path(os.environ["ATLAS_ROOT"])
        data = root / "mvtec/bottle"
        folder = Path("artifacts/bottle")
        split_info = json.loads((folder / "split.json").read_text())
        fit = set(split_info["fit"])
        cal = set(split_info["calibration"])
        self.assertFalse(fit & cal)
        self.assertEqual(
            fit | cal, {p.name for p in (data / "train/good").glob("*.png")}
        )
        with (folder / "predictions.csv").open() as f:
            rows = list(csv.DictReader(f))
        paths = [data / r["file"] for r in rows]
        self.assertEqual(paths, sorted((data / "test").glob("*/*.png")))
        torch.set_num_threads(6)
        net = backbone(root)
        model = torch.load(folder / "model.pt", map_location="cpu", weights_only=True)
        self.assertEqual(
            model["threshold"], cutoff(list(split_info["calibration"].values()))
        )
        for hm, p, r in zip(score(net, paths, model), paths, rows, strict=True):
            self.assertEqual(int(mask(p).any()), int(r["actual"]))
            self.assertTrue(np.isclose(hm.max(), float(r["score"]), atol=1e-4))
            self.assertEqual(int(hm.max() > model["threshold"]), int(r["flagged"]))


if __name__ == "__main__":
    unittest.main()
