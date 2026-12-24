# Defect Atlas

**Industrial visual inspection with two anomaly detectors, interactive 3D heatmaps and a reproducible error analysis.** Built by [Mayur Patil](https://github.com/mayur18-ai).

[Try live inspection](https://mayur18-ai.github.io/defect-atlas/) · [Explore 1,725 cases](https://mayur18-ai.github.io/defect-atlas/lab/) · [Read the findings](reports/comparison/Findings.md) · [Reproduce the experiments](docs/experiments.md)

[![Docker verification](https://github.com/mayur18-ai/defect-atlas/actions/workflows/docker.yml/badge.svg)](https://github.com/mayur18-ai/defect-atlas/actions/workflows/docker.yml) [![Deploy browser inspection](https://github.com/mayur18-ai/defect-atlas/actions/workflows/pages.yml/badge.svg)](https://github.com/mayur18-ai/defect-atlas/actions/workflows/pages.yml)

![Defect Atlas showing the surface of a damaged bottle rim, the source photo and both model decisions](docs/inspection.png)

## What changed when we switched detectors?

On the same 1,725 held-out images, PatchCore caught **284 defects the baseline missed** and missed **55 the baseline caught**. That is a net gain of 229 detections and five extra false alarms. The strongest model depends on the product and the cost of a missed defect.

| MVTec AD · 15 categories | Location-aware baseline | PatchCore variant |
| --- | ---: | ---: |
| Defects found out of 1,258 | 759 | 988 |
| Defect recall | 60.3% | 78.5% |
| False alarms out of 467 normal images | 36 | 41 |
| Mean image AUROC | 0.9085 | 0.9371 |
| Mean pixel AUROC at 224 × 224 | 0.9685 | 0.9644 |

AUROC averages weight categories equally. Counts and recall pool images. Image detection improved while average pixel localization declined slightly. The [per-category results](reports/comparison/categories.csv) and [499 baseline misses](reports/comparison/misses.csv) make this trade-off inspectable.

## Try it in a minute

1. Open the [demo](https://mayur18-ai.github.io/defect-atlas/) and click **Try sample batch**. Compare the intact bottle rim with the damaged one, then download the PDF.
2. Choose a product category and drop in a photo. Match the sample's angle, framing and background. Switch models or rotate the map. Height shows relative anomaly intensity within the photo. It does not measure depth or defect probability.
3. Open the [benchmark lab](https://mayur18-ai.github.io/defect-atlas/lab/) and select **Miss analysis**. Pick a recovered defect and compare the two heatmaps with the reference annotation.

| Edition | How it works | Best for |
| --- | --- | --- |
| Public inspector | ONNX Runtime Web evaluates new photos on your device. Samples use saved results. | Private photo checks, webcam, batches and reports |
| Benchmark lab | Precomputed predictions, annotations and maps from the held-out test split | Comparing models and investigating mistakes |
| Docker | FastAPI runs the original PyTorch pipeline on your computer | Python integration, API requests and reproducibility |

The public inspector downloads roughly 50 MB per product on first use plus a shared 15 MB WebAssembly runtime. Photos and video frames stay in the browser. The Docker interface sends them to your local service. Browser resizing and floating-point arithmetic can slightly change scores, especially near the cutoff. Benchmark metrics above come from the Python pipeline.

Each batch takes up to 25 files in one product category. Either model can send an item to review. Unreadable files appear separately. Use the camera only with permission and stop it to retain the last result for inspection.

## Run live inspection with Docker

Use Docker Compose on a Linux x86-64 host or Docker Desktop configured for Linux containers. The first build downloads the [versioned CPU model bundle](https://github.com/mayur18-ai/defect-atlas/releases/tag/models-v1) and the ResNet-18 weights. The build verifies both SHA-256 digests. No GPU, API key or full training dataset is required.

```sh
git clone https://github.com/mayur18-ai/defect-atlas.git
cd defect-atlas
docker compose up --build --wait
```

Open [the inspector](http://127.0.0.1:8765/) and click **Try sample batch**. Switch models, inspect a heatmap and choose **Download batch PDF**. You can also try the [API docs](http://127.0.0.1:8765/docs) or send a multipart request.

```sh
curl -F category=bottle -F file=@bottle.png http://127.0.0.1:8765/api/predict
docker compose down
```

The container runs as an unprivileged user with a read-only filesystem and temporary scratch space. Compose publishes only to loopback. Stop any existing server on port 8765 first. To check a running instance, run `python deploy/smoke.py`. The [Docker workflow](.github/workflows/docker.yml) exercises all 30 example predictions and PDF generation.

## How the models work

Both detectors use a frozen ResNet-18 and the same normal-only fitting and calibration sets. Of 3,629 normal training images, 2,893 fit the detectors and 736 set category-specific thresholds. Both use a 95% split-conformal cutoff with strict exceedance.

- **Baseline** learns a Gaussian feature distribution at each patch location. A high Mahalanobis distance signals an unusual patch at that position.
- **PatchCore** searches a bank of 2,048 representative normal patches per category. It reweights the largest nearest-neighbor distance using nine support patches.

The implementation adapts [PaDiM](https://arxiv.org/abs/2011.08785) and [PatchCore](https://arxiv.org/abs/2106.08265). See the [experiment guide](docs/experiments.md) for training, calibration, replay and the Windows setup.

## Project map

| Path | Purpose |
| --- | --- |
| [atlas.py](atlas.py) · [patchcore.py](patchcore.py) | Model fitting, scoring and spatial maps |
| [compare.py](compare.py) · [reports/comparison](reports/comparison) | Paired evaluation, raw results and error analysis |
| [live.py](live.py) · [live-ui](live-ui) | FastAPI service and interactive inspection interface |
| [browser_export.py](browser_export.py) · [browser](browser) | ONNX export, local browser inference and client-side reports |
| [inspection_pdf.py](inspection_pdf.py) | In-memory PDF reports with model comparisons |
| [lab-ui](lab-ui) · [lab_export.py](lab_export.py) | Rebuild the offline benchmark explorer |

## Verification

The [model build](https://github.com/mayur18-ai/defect-atlas/actions/runs/51635714129) reconstructed the models from the pinned dataset on Linux. The [container test](https://github.com/mayur18-ai/defect-atlas/actions/runs/51637832269) ran both detectors on 30 examples and exported a PDF. The [browser parity check](check_browser_parity.py) reproduced both Python decisions on one normal and one defective example per category. These are engineering checks, separate from the 1,725-image benchmark.

## Limits and attribution

Camera angle, focus, lighting and background can trigger false alarms. The two models missed 215 of the same defects. A clear result still needs independent validation before any production use. The test set has informed this analysis, so future tuning needs fresh evaluation data.

Data and adapted examples from [MVTec AD](https://www.mvtec.com/research-teaching/datasets/mvtec-ad), © 2019 MVTec Software GmbH, Bergmann et al., CVPR 2019. The examples, derived visualizations and benchmark assets are shared for noncommercial use under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The lab uses resized previews, model overlays and reference masks. Inter and DM Mono licenses accompany the fonts in [lab-ui](lab-ui).
