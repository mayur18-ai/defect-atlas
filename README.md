# Defect Atlas

**Industrial visual inspection with two anomaly detectors, interactive 3D heatmaps and a reproducible error analysis.** Built by [Mayur Patil](https://github.com/mayur18-ai).

[Explore the benchmark](https://mayur18-ai.github.io/defect-atlas/) · [Read the findings](reports/comparison/Findings.md) · [Reproduce the experiments](docs/experiments.md)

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

1. Open the [interactive lab](https://mayur18-ai.github.io/defect-atlas/) and select **Miss analysis**.
2. Choose a recovered defect. Switch between **Baseline** and **PatchCore** and compare their maps with the reference annotation.
3. Rotate the 3D surface or switch to the heatmap. Peaks show relative anomaly intensity within that photo. They do not measure physical depth or the probability of a defect.

The browser lab explores recorded predictions. The FastAPI application adds new photo uploads, batches of up to 25 images, opt-in webcam inspection, and PDF or JSON downloads. A batch item goes to review if either detector flags it.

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
| [inspection_pdf.py](inspection_pdf.py) | In-memory PDF reports with model comparisons |
| [lab-ui](lab-ui) · [lab_export.py](lab_export.py) | Rebuild the offline benchmark explorer |

## Limits and attribution

Camera angle, focus, lighting and background can trigger false alarms. The two models missed 215 of the same defects. A clear result still needs independent validation before any production use. The test set has informed this analysis, so future tuning needs fresh evaluation data.

Data and adapted examples from [MVTec AD](https://www.mvtec.com/research-teaching/datasets/mvtec-ad), © 2019 MVTec Software GmbH, Bergmann et al., CVPR 2019. The examples, derived visualizations and benchmark assets are shared for noncommercial use under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The lab uses resized previews, model overlays and reference masks. Inter and DM Mono licenses accompany the fonts in [lab-ui](lab-ui).
