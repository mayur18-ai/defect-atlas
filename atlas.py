"""Defect Atlas: normal-only, location-aware patch modeling for MVTec AD."""

import argparse
import csv
import hashlib
import json
import math
import urllib.request
from pathlib import Path
from time import perf_counter

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image
from scipy.ndimage import gaussian_filter
from sklearn.metrics import average_precision_score, roc_auc_score
from torchvision.models import resnet18
from torchvision.transforms import Compose, Normalize, Resize, ToTensor

from download import CATEGORIES

SEED = 42
SIZE = 224
SIDE = 28
DIM = 96
RIDGE = 0.01
WEIGHTS = "resnet18-f37072fd.pth"
DIGEST = "f37072fd47e89c5e827621c5baffa7500819f7896bbacec160b1a16c560e07ec"
transform = Compose(
    [
        Resize((SIZE, SIZE)),
        ToTensor(),
        Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ]
)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def backbone(cache):
    path = cache / WEIGHTS
    if not path.exists():
        cache.mkdir(exist_ok=True, parents=True)
        urllib.request.urlretrieve(
            "https://download.pytorch.org/models/" + WEIGHTS, path
        )
    if digest(path) != DIGEST:
        raise ValueError("Unexpected ResNet-18 weights")
    net = resnet18(weights=None)
    net.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
    return net.eval().to(memory_format=torch.channels_last)


def split(train):
    if len(train) < 40:
        raise ValueError("Need at least 40 normal training images")
    indices = np.random.default_rng(SEED).permutation(len(train))
    n = max(19, math.ceil(len(train) * 0.2))
    return [train[i] for i in indices[n:]], [train[i] for i in indices[:n]]


def cutoff(scores):
    # One-sided 95% split-conformal order statistic, with strict exceedance.
    rank = math.ceil(0.95 * (len(scores) + 1))
    if rank > len(scores):
        raise ValueError("Need at least 19 calibration scores")
    return float(np.sort(scores)[rank - 1])


def read(path):
    if isinstance(path, Image.Image):
        return transform(path.convert("RGB"))
    with Image.open(path) as im:
        return transform(im.convert("RGB"))


@torch.inference_mode()
def batches(net, paths, indices):
    for start in range(0, len(paths), 12):
        x = torch.stack([read(p) for p in paths[start : start + 12]]).contiguous(
            memory_format=torch.channels_last
        )
        a = net.layer1(net.maxpool(net.relu(net.bn1(net.conv1(x)))))
        b = net.layer2(a)
        c = net.layer3(b)
        patches = torch.cat(
            [F.avg_pool2d(a, 2), b, F.interpolate(c, scale_factor=2)], 1
        )
        yield patches[:, indices].flatten(2).transpose(1, 2)


def fit(net, paths):
    indices = torch.randperm(448, generator=torch.Generator().manual_seed(SEED))[:DIM]
    features = torch.cat(list(batches(net, paths, indices)), 0)
    mean = features.mean(0)
    x = (features - mean).transpose(0, 1).contiguous()
    cov = x.transpose(1, 2) @ x / (len(paths) - 1)
    cov.diagonal(dim1=1, dim2=2).add_(RIDGE)
    return {
        "mean": mean,
        "precision": torch.cholesky_inverse(torch.linalg.cholesky(cov)),
        "indices": indices,
    }


def score(net, paths, model):
    for features in batches(net, paths, model["indices"]):
        x = (features - model["mean"]).transpose(0, 1)
        dist = ((x @ model["precision"]) * x).sum(-1).clamp_min(0).sqrt().T
        heat = F.interpolate(
            dist.reshape(-1, 1, SIDE, SIDE),
            size=SIZE,
            mode="bilinear",
            align_corners=False,
        )
        for array in heat[:, 0].numpy():
            yield gaussian_filter(array, sigma=4)


def mask(path):
    if path.parent.name == "good":
        return np.zeros((SIZE, SIZE), dtype=bool)
    p = path.parents[2] / "ground_truth" / path.parent.name / (path.stem + "_mask.png")
    with Image.open(p) as im:
        return (
            np.asarray(im.convert("L").resize((SIZE, SIZE), Image.Resampling.NEAREST))
            > 0
        )


def counts(y, pred):
    return {
        k: int(np.count_nonzero((y == a) & (pred == b)))
        for k, a, b in [("tp", 1, 1), ("tn", 0, 0), ("fp", 0, 1), ("fn", 1, 0)]
    }


def train(net, folder, out):
    tic = perf_counter()
    out.mkdir(parents=True, exist_ok=True)
    training = sorted((folder / "train/good").glob("*.png"))
    fitting, calibration = split(training)
    print(folder.name, "fit", len(fitting), "calibrate", len(calibration), flush=True)
    model = fit(net, fitting)
    scores = [float(m.max()) for m in score(net, calibration, model)]
    limit = cutoff(scores)
    model.update(threshold=limit, category=folder.name, version=1)
    torch.save(model, out / "model.pt")
    (out / "split.json").write_text(
        json.dumps(
            {
                "seed": SEED,
                "fit": [p.name for p in fitting],
                "calibration": {p.name: s for p, s in zip(calibration, scores)},
            },
            indent=2,
        )
    )
    # The test set only enters after the model and cutoff are fixed.
    model = torch.load(out / "model.pt", map_location="cpu", weights_only=True)
    test = sorted((folder / "test").glob("*/*.png"))
    maps = np.stack(list(score(net, test, model)))
    gt = np.stack([mask(p) for p in test])
    y = np.array([p.parent.name != "good" for p in test])
    if not np.array_equal(gt.any((1, 2)), y):
        raise ValueError("Missing or empty defect mask at evaluation resolution")
    values = maps.max((1, 2))
    pred = values > limit
    rows = [
        {
            "file": p.relative_to(folder).as_posix(),
            "defect": p.parent.name,
            "score": float(v),
            "flagged": int(flag),
            "actual": int(label),
        }
        for p, v, flag, label in zip(test, values, pred, y)
    ]
    with (out / "predictions.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    np.savez_compressed(out / "heatmaps.npz", maps=maps)
    metrics = dict(
        category=folder.name,
        fit=len(fitting),
        calibration=len(calibration),
        test=len(test),
        normal=int((~y).sum()),
        anomalous=int(y.sum()),
        threshold=limit,
        image_auroc=float(roc_auc_score(y, values)),
        image_ap=float(average_precision_score(y, values)),
        pixel_auroc_224=float(roc_auc_score(gt.ravel(), maps.ravel())),
        **counts(y, pred),
    )
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(metrics, round(perf_counter() - tic, 1), "seconds", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path, help="Data directory passed to download.py")
    ap.add_argument("--category", choices=CATEGORIES + ["all"], default="bottle")
    ap.add_argument("--out", type=Path, default=Path("artifacts"))
    ap.add_argument(
        "--image", type=Path, help="Score a single local image with a saved model"
    )
    ap.add_argument("--threads", type=int, default=6)
    args = ap.parse_args()
    torch.set_num_threads(args.threads)
    net = backbone(args.root)
    if args.image:
        model = torch.load(
            args.out / args.category / "model.pt", map_location="cpu", weights_only=True
        )
        result = float(next(score(net, [args.image], model)).max())
        print(
            json.dumps(
                {
                    "score": result,
                    "threshold": model["threshold"],
                    "flagged": result > model["threshold"],
                }
            )
        )
        return
    for cat in CATEGORIES if args.category == "all" else [args.category]:
        train(net, args.root / "mvtec" / cat, args.out / cat)


if __name__ == "__main__":
    main()
