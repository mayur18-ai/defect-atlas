"""Build the local lab, with an optional reduced-bandwidth copy for private hosting."""

import argparse
import base64
import json
from io import BytesIO
from pathlib import Path
from shutil import copyfile

from PIL import Image

from compare import CATEGORIES, audit, report


def packed_url(im, quality):
    out = BytesIO()
    im.save(out, "WEBP", quality=quality, method=4)
    return "data:image/webp;base64," + base64.b64encode(out.getvalue()).decode()


def unpack(url):
    return Image.open(BytesIO(base64.b64decode(url.split(",")[1])))


def compact(src, dest):
    dest.mkdir(exist_ok=True, parents=True)
    for path in src.iterdir():
        if path.stem not in CATEGORIES:
            copyfile(path, dest / path.name)
            continue
        raw = path.read_text()
        cat, items = json.loads("[" + raw[len("loadCategory(") : -2] + "]")
        for key, (photo, field) in items.items():
            # Retain separate channels and the entire field of view.
            image = unpack(photo).resize((144, 144), Image.Resampling.LANCZOS)
            grid = unpack(field).resize((32, 32), Image.Resampling.BOX)
            # Quantize intensities to 32 levels and keep the annotation separate.
            r, g, m = grid.split()
            grid = Image.merge(
                "RGB",
                (
                    r.point(lambda x: round(x / 8) * 8),
                    g.point(lambda x: round(x / 8) * 8),
                    m.point(lambda x: 255 if x > 8 else 0),
                ),
            )
            out = BytesIO()
            grid.save(out, "PNG", optimize=True)
            items[key] = [
                packed_url(image, 52),
                "data:image/png;base64," + base64.b64encode(out.getvalue()).decode(),
            ]
        (dest / path.name).write_text(
            "loadCategory("
            + json.dumps(cat)
            + ","
            + json.dumps(items, separators=(",", ":"))
            + ");"
        )
        print(cat, (dest / path.name).stat().st_size, flush=True)
    s = dest / "app.js"
    s.write_text(
        s.read_text(encoding="utf-8-sig").replace(
            "sc.drawImage(m,0,0);", "sc.drawImage(m,0,0,64,64);"
        ),
        encoding="utf-8",
    )
    s = dest / "surface.js"
    s.write_text(
        s.read_text(encoding="utf-8-sig").replace(
            "sc.drawImage(m,0,0);", "sc.drawImage(m,0,0,64,64);"
        ),
        encoding="utf-8",
    )
    s = dest / "index.html"
    s.write_text(
        s.read_text(encoding="utf-8-sig").replace(
            "The benchmark compares",
            "Hosted previews use compressed images and downsampled maps. Metrics use the original model outputs. The benchmark compares",
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path)
    ap.add_argument("--compact", type=Path)
    args = ap.parse_args()
    lab = Path("Lab")
    if args.root:
        lab.mkdir(exist_ok=True)
        for path in Path("lab-ui").iterdir():
            copyfile(path, lab / path.name)
        for cat in CATEGORIES:
            audit(args.root / "mvtec", cat, lab)
        report(args.root / "mvtec", lab)
    if args.compact:
        compact(lab, args.compact)
