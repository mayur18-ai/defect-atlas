"""Local FastAPI service for interactive Defect Atlas inspections."""

import os
from functools import lru_cache
from pathlib import Path
from threading import Lock
from time import perf_counter
from typing import Literal

import numpy as np
import torch
from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps
from starlette.middleware.trustedhost import TrustedHostMiddleware

import atlas
import patchcore
from download import CATEGORIES
from inspection_pdf import Report, build_pdf
from viewer import encode

ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv("ATLAS_DATA", "D:/DefectAtlasData"))
LIMIT = 10 * 1024**2
INFERENCE = Lock()
app = FastAPI(title="Defect Atlas", version="1.0")
hosts = ["localhost", "127.0.0.1", "testserver"]
hosts.extend(h.strip() for h in os.getenv("ATLAS_HOSTS", "").split(",") if h.strip())
if os.getenv("SPACE_HOST"):
    hosts.append(os.environ["SPACE_HOST"])
app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)
torch.set_num_threads(min(os.cpu_count() or 1, 4))


@app.middleware("http")
async def limits(request: Request, call_next):
    if request.method == "POST":
        if request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail": "Use the inspection page."}, 403)
        size = request.headers.get("content-length", "")
        if not size.isdecimal() or "transfer-encoding" in request.headers:
            return JSONResponse({"detail": "Content-Length required."}, 411)
        if int(size) > LIMIT + 65536:
            return JSONResponse({"detail": "Choose an image under 10 MiB."}, 413)
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def weights(category):
    return [
        ROOT / "artifacts" / folder / category / "model.pt"
        for folder in ("benchmark", "patchcore")
    ]


def available(category):
    return (DATA / atlas.WEIGHTS).is_file() and all(
        p.is_file() for p in weights(category)
    )


@lru_cache(maxsize=1)
def backbone():
    return atlas.backbone(DATA)


@lru_cache(maxsize=3)
def models(category):
    pair = [
        torch.load(p, map_location="cpu", weights_only=True) for p in weights(category)
    ]
    if any(model["category"] != category for model in pair):
        raise HTTPException(503, "Model category mismatch. Check the saved weights.")
    return pair


def decode(stream):
    try:
        with Image.open(stream, formats=["JPEG", "PNG", "WEBP"]) as im:
            if im.width * im.height > 16_000_000 or max(im.size) > 16384:
                raise HTTPException(
                    413,
                    "Resize to 16 megapixels or fewer and at most 16,384 pixels per side.",
                )
            if getattr(im, "is_animated", False):
                raise HTTPException(415, "Choose a still image.")
            rgb = ImageOps.exif_transpose(im).convert("RGB")
            rgb.info.clear()
            return rgb
    except Image.DecompressionBombError as exc:
        raise HTTPException(413, "Image dimensions are too large.") from exc
    except (OSError, ValueError, SyntaxError, EOFError) as exc:
        raise HTTPException(415, "Choose a readable JPEG, PNG or WebP image.") from exc


def layer(array):
    # Local contrast for display only. Decisions always use the raw scores.
    scaled = (array - array.min()) / max(float(np.ptp(array)), 1e-8)
    return Image.fromarray((scaled * 255).astype("uint8")).resize(
        (64, 64), Image.Resampling.BILINEAR
    )


def decision(value, model):
    cutoff = float(model["threshold"])
    return dict(score=float(value), cutoff=cutoff, flagged=bool(value > cutoff))


@torch.inference_mode()
def inspect_image(category, stream):
    if category not in CATEGORIES:
        raise HTTPException(422, "Choose one of the supported product categories.")
    if not available(category):
        raise HTTPException(503, "Model files are missing for this category.")
    with INFERENCE:
        start = perf_counter()
        image = decode(stream)
        base, pc = models(category)
        net = backbone()
        base_map = next(atlas.score(net, [image], base))
        score, pc_map = next(patchcore.evaluate(net, [image], pc["bank"]))
        elapsed = round(1000 * (perf_counter() - start))
        # Same channel convention as the benchmark. No reference mask for uploads.
        maps = Image.merge(
            "RGB", (layer(base_map), layer(pc_map), Image.new("L", (64, 64)))
        )
        return dict(
            category=category,
            width=image.width,
            height=image.height,
            inference_ms=elapsed,
            baseline=decision(float(base_map.max()), base),
            patchcore=decision(score, pc),
            photo=encode(image.resize((448, 448)), "WEBP"),
            maps=encode(maps, "PNG"),
        )


@app.get("/api/health")
def health():
    ready = [cat for cat in CATEGORIES if available(cat)]
    return dict(categories=ready, lab=(ROOT / "Lab/index.html").is_file())


@app.post("/api/predict")
def predict(file: UploadFile, category: str = Form(...)):
    """Inspect a still image using both models. The category selects the normal reference."""
    if file.size is None or file.size > LIMIT:
        raise HTTPException(413, "Choose an image under 10 MiB.")
    return inspect_image(category, file.file)


@app.post(
    "/api/report",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def report_pdf(report: Report):
    """Export displayed inspection results, including skipped files, as a PDF."""
    try:
        pdf = build_pdf(report)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise HTTPException(
            422, "Invalid inspection preview. Run inspection again."
        ) from exc
    return Response(
        pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="defect-atlas-{report.category}.pdf"'
        },
    )


@app.get("/api/example/{category}/{kind}")
def example(category: str, kind: Literal["normal", "defect"]):
    if category not in CATEGORIES:
        raise HTTPException(422, "Unknown category.")
    folder = DATA / "mvtec" / category / "test"
    path = next(
        (
            p
            for p in sorted(folder.glob("*/*.png"))
            if (p.parent.name == "good") == (kind == "normal")
        ),
        None,
    )
    if not path:
        raise HTTPException(404, "No example available. Upload your own photo.")
    with path.open("rb") as stream:
        return inspect_image(category, stream)


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(ROOT / "live-ui/index.html")


app.mount("/assets", StaticFiles(directory=ROOT / "lab-ui"), name="assets")
app.mount("/live", StaticFiles(directory=ROOT / "live-ui"), name="live")
if (ROOT / "Lab/index.html").is_file():
    app.mount("/lab", StaticFiles(directory=ROOT / "Lab", html=True), name="lab")
