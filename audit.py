"""Check source archive contents, split separation and annotation coverage."""

import csv
import hashlib
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

from download import CATEGORIES, SHA


def inspect(path):
    with Image.open(path) as im:
        size = im.size
        im.verify()
    with path.open("rb") as stream:
        return size, hashlib.file_digest(stream, "sha256").hexdigest()


def audit(root):
    if (root / ".complete").read_text() != SHA:
        raise ValueError("Extract the verified archive first")
    rows = []
    all_train = set()
    all_test = set()
    for cat in CATEGORIES:
        folder = root / cat
        paths = sorted(folder.rglob("*.png"))
        with ThreadPoolExecutor(4) as pool:
            info = dict(zip(paths, pool.map(inspect, paths)))
        train = list((folder / "train/good").glob("*.png"))
        good = list((folder / "test/good").glob("*.png"))
        bad = [p for p in (folder / "test").glob("*/*.png") if p.parent.name != "good"]
        masks = list((folder / "ground_truth").glob("*/*.png"))
        if not (
            train
            and good
            and bad
            and len(bad) == len(masks)
            and len(train) + len(good) + len(bad) + len(masks) == len(paths)
        ):
            raise ValueError(f"Unexpected directory layout in {cat}")
        for p in bad:
            mask = folder / "ground_truth" / p.parent.name / (p.stem + "_mask.png")
            if info[p][0] != info[mask][0]:
                raise ValueError(f"Incorrect mask dimensions at {mask}")
        all_train.update(info[p][1] for p in train)
        all_test.update(info[p][1] for p in good + bad)
        rows.append(
            {
                "category": cat,
                "train_good": len(train),
                "test_good": len(good),
                "test_defective": len(bad),
                "masks": len(masks),
            }
        )
        print(rows[-1], flush=True)
    if all_train & all_test:
        raise ValueError("Exact duplicate across train/test")
    total = sum(r["train_good"] + r["test_good"] + r["test_defective"] for r in rows)
    if total != 5354:
        raise ValueError(f"Expected 5354 images, got {total}")
    Path("reports").mkdir(exist_ok=True)
    with open("reports/inventory.csv", "w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(total, "images verified, no identical file shared between train and test.")


if __name__ == "__main__":
    audit(Path(sys.argv[1]) / "mvtec")
