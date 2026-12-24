"""Download and verify the MVTec AD archive. Requires Python 3.12+."""

import argparse
import hashlib
import tarfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

URL = "https://huggingface.co/datasets/ProgrammerGnome/MVTecAD/resolve/fce0ee9e78984786c13c751b3e992885ddb225a2/mvtec_anomaly_detection.tar.xz"
SHA = "cf4313b13603bec67abb49ca959488f7eedce2a9f7795ec54446c649ac98cd3d"
SIZE = 5264982680
CHUNK = 32 * 1024**2
CATEGORIES = [
    "bottle",
    "cable",
    "capsule",
    "carpet",
    "grid",
    "hazelnut",
    "leather",
    "metal_nut",
    "pill",
    "screw",
    "tile",
    "toothbrush",
    "transistor",
    "wood",
    "zipper",
]


def fetch(root, workers):
    root.mkdir(exist_ok=True, parents=True)
    archive = root / "mvtec_anomaly_detection.tar.xz"
    temp = archive.with_suffix(".partial")
    if not archive.exists():
        with temp.open("ab") as f:
            f.truncate(SIZE)

        def piece(start):
            stop = min(start + CHUNK, SIZE)
            mark = root / f".done-{start}"
            if mark.exists():
                with temp.open("rb") as f:
                    f.seek(start)
                    if (
                        hashlib.sha256(f.read(stop - start)).hexdigest()
                        == mark.read_text()
                    ):
                        return
            for attempt in range(6):
                try:
                    req = urllib.request.Request(
                        URL, headers={"Range": f"bytes={start}-{stop - 1}"}
                    )
                    with urllib.request.urlopen(req, timeout=90) as res:
                        if (
                            res.headers.get("Content-Range")
                            != f"bytes {start}-{stop - 1}/{SIZE}"
                        ):
                            raise ValueError("Server returned unexpected range")
                        buf = res.read(stop - start)
                    if len(buf) != stop - start:
                        raise EOFError()
                    with temp.open("r+b") as f:
                        f.seek(start)
                        f.write(buf)
                    mark.write_text(hashlib.sha256(buf).hexdigest())
                    print("received", start, flush=True)
                    return
                except (OSError, EOFError, ValueError) as err:
                    print(
                        type(err).__name__, getattr(err, "code", ""), start, flush=True
                    )
                    if attempt == 5:
                        raise
                    time.sleep(2**attempt)

        with ThreadPoolExecutor(workers) as pool:
            list(pool.map(piece, range(0, SIZE, CHUNK)))
    target = archive if archive.exists() else temp
    with target.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != SHA:
            raise ValueError("Archive digest mismatch")
    if target == temp:
        temp.rename(archive)
        for i in range(0, SIZE, CHUNK):
            (root / f".done-{i}").unlink(missing_ok=True)
    print("Verified", SHA, flush=True)
    return archive


def extract(archive, root):
    root.mkdir(exist_ok=True)
    if (root / ".complete").exists():
        return
    seen = set()
    with tarfile.open(archive, "r|xz", bufsize=1024 * 1024) as tar:
        for m in tar:
            if not m.isfile():
                continue
            if m.size > 32 * 1024**2 or m.name in seen:
                raise ValueError(m.name)
            seen.add(m.name)
            tar.extract(m, root, filter="data")
            if len(seen) % 500 == 0:
                print(len(seen), m.name, flush=True)
    for cat in CATEGORIES:
        if not (root / cat / "train/good").is_dir():
            raise ValueError(cat)
    (root / ".complete").write_text(SHA)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()
    extract(fetch(args.root, args.workers), args.root / "mvtec")
