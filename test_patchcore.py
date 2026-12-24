"""Check reproducibility, thresholds and sample-level alignment of PatchCore."""

import os
import unittest
from pathlib import Path

import numpy as np
import torch

from atlas import backbone
from compare import audit, label
from patchcore import CATEGORIES, OUT, coreset, evaluate


class Tests(unittest.TestCase):
    def test_coreset(self):
        x = torch.arange(720, dtype=torch.float32).reshape(120, 6)
        subset, ids = coreset(x, 4, 10)
        self.assertEqual(len(ids.unique()), 40)
        torch.testing.assert_close(subset, x[ids])
        torch.testing.assert_close(ids, coreset(x, 4, 10)[1])

    def test_classification(self):
        self.assertEqual(label(1, 0, 1), "Recovered")
        self.assertEqual(label(1, 1, 0), "Regression")
        self.assertEqual(label(1, 0, 0), "Both missed")
        self.assertEqual(label(0, 0, 1), "New false alarm")
        self.assertEqual(label(0, 1, 0), "Resolved alarm")

    @unittest.skipUnless(os.getenv("ATLAS_ROOT"), "Set ATLAS_ROOT for the full audit")
    def test_all(self):
        root = Path(os.environ["ATLAS_ROOT"])
        torch.set_num_threads(5)
        net = backbone(root)
        n = misses = 0
        for cat in CATEGORIES:
            with self.subTest(category=cat):
                model = torch.load(
                    OUT / cat / "model.pt", weights_only=True, map_location="cpu"
                )
                s, cases = audit(root / "mvtec", cat)
                self.assertEqual(model["category"], cat)
                self.assertEqual(model["indices"].unique().numel(), 2048)
                self.assertEqual(model["threshold"], s["pc_threshold"])
                samples = list({r["outcome"]: r for r in cases}.values())
                paths = [root / "mvtec" / cat / r["file"] for r in samples]
                for r, (score, heat) in zip(
                    samples, evaluate(net, paths, model["bank"]), strict=True
                ):
                    self.assertAlmostEqual(score, r["patchcore"], delta=0.001)
                    self.assertEqual(
                        score > model["threshold"], r["patchcore"] > model["threshold"]
                    )
                    self.assertTrue(np.isfinite(heat).all())
                n += len(cases)
                misses += s["Recovered"] + s["Both missed"]
        self.assertEqual((n, misses), (1725, 499))


if __name__ == "__main__":
    unittest.main()
