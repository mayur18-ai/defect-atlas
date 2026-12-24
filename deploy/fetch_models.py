"""Download the versioned runtime assets into a clean Docker build stage."""

import hashlib
from pathlib import Path
import shutil
import time
from urllib.request import urlopen
from zipfile import ZipFile

RELEASE = "https://github.com/mayur18-ai/defect-atlas/releases/download/models-v1/"
BACKBONE = "resnet18-f37072fd.pth"
DIGEST = "f37072fd47e89c5e827621c5baffa7500819f7896bbacec160b1a16c560e07ec"


def fetch(url, destination, sha):
    destination.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(3):
        try:
            with urlopen(url, timeout=150) as stream, destination.open("wb") as out:
                shutil.copyfileobj(stream, out, 1024**2)
            with destination.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != sha:
                    raise ValueError("Checksum mismatch for " + destination.name)
            return
        except (OSError, ValueError):
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))


if __name__ == "__main__":
    expected, name = Path("models.sha256").read_text().split()
    fetch(RELEASE + name, Path(name), expected)
    with ZipFile(name) as archive:
        archive.extractall("runtime")
    fetch(
        "https://download.pytorch.org/models/" + BACKBONE,
        Path("runtime/data") / BACKBONE,
        DIGEST,
    )
