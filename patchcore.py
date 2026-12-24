"""CPU PatchCore variant for the matching MVTec AD split."""

import argparse
import csv
import json
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from scipy.ndimage import gaussian_filter
from sklearn.metrics import average_precision_score, roc_auc_score

from atlas import SEED, SIDE, SIZE, backbone, counts, cutoff, mask, read, split
from download import CATEGORIES

BASE = Path("artifacts/benchmark")
OUT = Path("artifacts/patchcore")


@torch.inference_mode()
def descriptors(net, paths):
    """Average 3x3 neighborhoods, concatenate ResNet-18 layers 2 and 3."""
    for i in range(0, len(paths), 12):
        x = torch.stack([read(p) for p in paths[i : i + 12]]).contiguous(
            memory_format=torch.channels_last
        )
        b = net.layer2(net.layer1(net.maxpool(net.relu(net.bn1(net.conv1(x))))))
        c = net.layer3(b)
        x = torch.cat(
            [
                F.avg_pool2d(b, 3, 1, 1),
                F.interpolate(
                    F.avg_pool2d(c, 3, 1, 1),
                    size=SIDE,
                    mode="bilinear",
                    align_corners=False,
                ),
            ],
            1,
        )
        yield x.permute(0, 2, 3, 1).reshape(len(x), SIDE * SIDE, -1).contiguous()


def coreset(x, shards=32, per_shard=64):
    """Sharded approximate greedy k-center on seeded random projections."""
    gen = torch.Generator().manual_seed(SEED)
    n, d = x.shape
    if n < shards * per_shard:
        raise ValueError("Too few patches")
    idx = torch.randperm(n, generator=gen)[: (n // shards) * shards].view(shards, -1)
    projected = (x @ torch.randn(d, 32, generator=gen))[idx]
    norm = (projected**2).sum(2)
    rows = torch.arange(shards)
    center = torch.zeros(shards, dtype=torch.long)
    best = torch.full_like(norm, float("inf"))
    selected = []
    for _ in range(per_shard):
        selected.append(idx[rows, center])
        v = projected[rows, center]
        distances = (
            norm
            + norm[rows, center, None]
            - 2 * torch.bmm(projected, v.unsqueeze(-1)).squeeze(-1)
        )
        best = torch.minimum(best, distances)
        best[rows, center] = -1
        center = best.argmax(1)
    ids = torch.cat(selected)
    return x[ids].clone(), ids


@torch.inference_mode()
def evaluate(net, paths, bank):
    """Nearest-patch map and support-reweighted image score."""
    for batch in descriptors(net, paths):
        x = batch.flatten(0, 1)
        distances, ids = torch.cdist(x, bank).min(1)
        maps = distances.view(len(batch), -1)
        peak, which = maps.max(1)
        rows = torch.arange(len(batch))
        nearest = ids.view(len(batch), -1)[rows, which]
        neighbors = torch.cdist(bank[nearest], bank).topk(9, largest=False).indices
        local = torch.linalg.vector_norm(
            batch[rows, which, None, :] - bank[neighbors], dim=-1
        )
        weight = 1 - torch.softmax(local, dim=1)[:, 0]
        scores = (weight * peak).numpy()
        high = F.interpolate(
            maps.view(-1, 1, SIDE, SIDE),
            size=SIZE,
            mode="bilinear",
            align_corners=False,
        )
        for s, h in zip(scores, high[:, 0].numpy()):
            yield float(s), gaussian_filter(h, sigma=4)


def run(net, folder):
    start = time.perf_counter()
    cat = folder.name
    out = OUT / cat
    out.mkdir(parents=True, exist_ok=True)
    prev = json.loads((BASE / cat / "split.json").read_text())
    fit, cal = split(sorted((folder / "train/good").glob("*.png")))
    assert [p.name for p in fit] == prev["fit"] and [p.name for p in cal] == list(
        prev["calibration"]
    )
    print(cat, len(fit), len(cal), flush=True)
    x = torch.cat(list(descriptors(net, fit))).flatten(0, 1)
    bank, ids = coreset(x)
    del x
    scores = [s for s, _ in evaluate(net, cal, bank)]
    threshold = cutoff(scores)
    torch.save(
        dict(bank=bank, indices=ids, threshold=threshold, category=cat, seed=SEED),
        out / "model.pt",
    )
    (out / "split.json").write_text(
        json.dumps(
            dict(
                seed=SEED,
                fit=prev["fit"],
                calibration=dict(zip(prev["calibration"], scores)),
            ),
            indent=2,
        )
    )
    model = torch.load(out / "model.pt", weights_only=True, map_location="cpu")
    paths = sorted((folder / "test").glob("*/*.png"))
    results = list(evaluate(net, paths, model["bank"]))
    values = np.array([s for s, _ in results])
    hm = np.stack([h for _, h in results])
    gt = np.stack([mask(p) for p in paths])
    y = np.array([p.parent.name != "good" for p in paths])
    assert np.array_equal(y, gt.any((1, 2))) and np.isfinite(values).all()
    pred = values > threshold
    with (out / "predictions.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["file", "defect", "score", "flagged", "actual"])
        for p, s, b, a in zip(paths, values, pred, y):
            w.writerow(
                [p.relative_to(folder).as_posix(), p.parent.name, s, int(b), int(a)]
            )
    np.savez_compressed(out / "heatmaps.npz", maps=hm)
    metrics = {
        "category": cat,
        "fit": len(fit),
        "calibration": len(cal),
        "test": len(paths),
        "normal": int((~y).sum()),
        "anomalous": int(y.sum()),
        "threshold": threshold,
        "image_auroc": roc_auc_score(y, values),
        "image_ap": average_precision_score(y, values),
        "pixel_auroc_224": roc_auc_score(gt.ravel(), hm.ravel()),
        **counts(y, pred),
    }
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(
        cat,
        metrics["tp"],
        metrics["fp"],
        round(metrics["image_auroc"], 4),
        round(time.perf_counter() - start, 1),
        flush=True,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--categories", nargs="+", choices=CATEGORIES, default=CATEGORIES)
    ap.add_argument("--threads", type=int, default=6)
    opts = ap.parse_args()
    torch.set_num_threads(opts.threads)
    net = backbone(opts.root)
    for name in opts.categories:
        run(net, opts.root / "mvtec" / name)
