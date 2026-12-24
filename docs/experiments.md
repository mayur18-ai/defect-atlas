# Defect Atlas experiments and local setup

Run the commands from the repository root. For a ready-to-run build with model weights and sample images included, follow the [Docker quick start](../README.md#run-live-inspection-with-docker). The steps below also cover training from the full dataset.

## On-device browser edition

The [Pages workflow](../.github/workflows/pages.yml) downloads the pinned model release, exports an ONNX graph per category and runs the static site in headless Chrome before deployment. Sample buttons read saved predictions. For a new file or camera frame, the browser resizes RGB pixels to 224 × 224 and executes the model using ONNX Runtime Web. The graph includes the backbone, both detectors, support weighting, smoothing and two display maps. The browser compares scores with the same saved cutoffs as Python. PDFs use jsPDF in the browser and ReportLab in FastAPI.

To build locally after fitting all categories and exporting the lab, set `ATLAS_DATA` to your training data root. Use the same Python environment as the inspector, Node.js 22 and an installed copy of Chrome.

```sh
python -m pip install onnx==1.21.0 playwright==1.58.0
npm ci --prefix browser --ignore-scripts
python browser_export.py artifacts/web
python browser/build.py artifacts/web
python check_browser.py
python check_browser_parity.py
python -m http.server 8080 --bind 127.0.0.1 --directory artifacts/web
```

The parity check uses one normal and one defective file per category. It checks the two binary decisions for each photo. Minor score differences can result from image decoding, resampling, or the numerical backend. The full benchmark in this repository uses PyTorch.

## Live photo inspection

Double-click **Start-Defect-Atlas.cmd** on the configured Windows machine or open [the local inspector](http://127.0.0.1:8765/) if it is running. Pick a product category, then upload a still JPEG, PNG or WebP up to 10 MiB and 16 megapixels. Changing the category rescores the current photo. Select a sample to replace it.

PatchCore and the baseline compare the image with normal examples of that product. Select either model to inspect its score and cutoff, rotate the 3D map, or overlay the heatmap on the square input. The vertical marker on each bar is the category cutoff. A higher score prompts review. Height and color show relative anomaly intensity within the image. They do not measure physical depth or defect probability. Camera position, framing, lighting and background can change predictions. Check the sample view before uploading and verify results manually.

The service listens on loopback only. FastAPI may temporarily spool uploads to disk during processing. The app keeps no photo archive. The browser retains the active image until replacement or reload. Downloaded JSON contains both model decisions and timing without the photo. The displayed time covers decoding, any cold model loading and both detectors, excluding transport, encoding and display.

### Batches and reports

Pick one category and select or drop up to 25 photos of that product. **Try sample batch** runs one normal and one defective MVTec example. The browser sends one image at a time to the existing local prediction endpoint. Select a completed item to inspect its 3D surface. Changing category reruns the batch. **Stop batch** keeps finished results and marks unfinished items as skipped. Unreadable or oversized files also appear separately. The browser holds the active batch until you replace it, clear it or reload the page.

**Download batch PDF** exports the entire list, including skipped items. **Download PDF** exports the selected image or camera result. The local PDF includes filenames, square previews, both heatmaps, scores, cutoffs and processing times. A batch item needs review if either detector flags it. A clear result means both scores were at or below their respective cutoffs. Each individual model still has its own decision in the viewer.

`POST /api/report` formats the supplied inspection results in memory. It does not independently verify their origin. Use the PDF as a review aid. Run `python -m unittest test_inspection_pdf` to test reporting and `python check_batch.py` with a running instance, Chrome, Playwright and the local dataset to exercise uploads, cancellation and downloads.

### Webcam inspection

Choose a category, compare the reference sample with your setup and click **Start camera**. Grant video access in Chrome or Edge on the local page. Keep the product centered in the square preview under steady lighting. For a bottle, aim straight down at the open rim. A different shape, background or camera angle can trigger a warning even when the item is intact. The models were evaluated on MVTec AD, so treat webcam results as experimental.

The browser sends up to two square JPEG frames per second to the local prediction service, one at a time. It requests video only and records no video file. The heatmap corresponds to the latest processed frame shown beside the decision. Click **Stop camera** to release the device and keep the latest result for inspection or JSON export. Switching tabs or leaving the page also stops the camera. To change categories, stop scanning first.

Run `python check_camera.py` with the same browser setup as the upload checks below. This test streams normal and defective MVTec examples through a simulated webcam and checks the model decisions, camera controls, cancellation and permission handling.

### Setup

Install `requirements-live.txt` in the project's Python environment. Set `ATLAS_DATA` to the cache containing the verified ResNet-18 weights and optional `mvtec/` sample data (default `D:/DefectAtlasData`). Generate both sets of category checkpoints using the training steps below. The service uses `artifacts/{benchmark,patchcore}/<category>/model.pt`. Weights, datasets and the optional exported `Lab/` are local files excluded from Git.

Run `python -m uvicorn live:app --host 127.0.0.1 --port 8765`. See [API docs](http://127.0.0.1:8765/docs) or submit multipart fields `category` and `file` to `POST /api/predict`. The response includes scores, cutoffs, flags, a square preview and a 64 × 64 PNG with baseline intensity in red and PatchCore in green. The [comparison report](../reports/comparison/Findings.md) covers the held-out benchmark.

Run `python -m unittest test_live` for upload validation and parity with saved scores. With the server running, Chrome and Playwright installed, run `python check_live.py` to exercise desktop and phone layouts.

## Original offline viewer

**Can a system learn what an intact bottle looks like and flag damage it has never seen?** This local experiment uses only normal training photos to fit the detector and choose a cutoff. The test set includes broken rims, contamination and intact bottles.

Open `Defect-Atlas.html` after generating the viewer. Choose **False alarm** to see the normal image that triggered an alert. Drag the opacity slider to compare the photo with the model heatmap. The right panel shows the independent reference annotation. All 83 predictions are embedded for offline inspection.

## First run · MVTec AD bottle

| Test outcome | Flagged | Cleared |
|---|---:|---:|
| Defective | 63 | 0 |
| Normal | 1 | 19 |

The 63 defects include 20 large breaks, 22 small breaks and 21 contamination cases. Image AUROC was **0.9976** and average precision was **0.9992**. Pixel AUROC was **0.9826** on masks resized to 224 × 224. Image AUROC measures ranking, independent of the chosen operating point.

The single false alarm, `test/good/006.png`, scored 16.69 against a cutoff of 12.15. Some genuine defects scored lower. Simply raising the cutoff to clear that image would miss defects. Only 20 intact bottles were tested, so one more false alarm would change the measured false positive rate by five percentage points. These findings apply to the bottle subset under the benchmark imaging conditions. They do not establish performance on a factory line.

## Reproduce on Windows

Use Python 3.13 with [uv](https://github.com/astral-sh/uv). Run from the repository root. Choose a data drive with space for both the 5.26 GB archive and its extracted images. The first run downloads ImageNet weights from PyTorch and the complete dataset from a pinned [MVTec AD mirror](https://huggingface.co/datasets/ProgrammerGnome/MVTecAD). The downloader resumes completed blocks and verifies the final SHA-256 before extraction.

```powershell
uv venv --python 3.13 .venv
uv pip install -r requirements-live.txt
$env:ATLAS_ROOT = 'D:/DefectAtlasData'
.venv/Scripts/python.exe download.py $env:ATLAS_ROOT
.venv/Scripts/python.exe audit.py $env:ATLAS_ROOT
.venv/Scripts/python.exe atlas.py $env:ATLAS_ROOT --category bottle
.venv/Scripts/python.exe -m unittest test_atlas -v
.venv/Scripts/python.exe viewer.py $env:ATLAS_ROOT
```

To score a single image using the fitted bottle model, replace the example path below with an aligned overhead bottle photo.

```powershell
.venv/Scripts/python.exe atlas.py $env:ATLAS_ROOT --image "$env:ATLAS_ROOT/mvtec/bottle/test/good/006.png"
```

For a different category use `--category cable` or another folder name. Each category needs its own fit. The original standalone report covers bottles. The benchmark below generates all 15 reports. The optional `test_viewer.py` runs against the generated bottle report with Playwright and Google Chrome.

## Experiment 02 · All 15 categories

On 1,725 held-out images the 15 models flagged 759 of 1,258 defective images (60.3% recall) and 36 of 467 normal images (7.7% false alarms). Mean image AUROC was 0.9085 and mean pixel AUROC was 0.9685. The calibrated cutoff missed 111 of 141 pill defects, including every crack and scratch. The bottle result alone overstates how well this method transfers across categories.

Open `Benchmark/index.html` locally. Choose a category to compare raw images, heatmaps and masks. Select a nonzero error count to go straight to missed defects or false alarms. Sorting and filtering the table leave the overall metrics unchanged. Use the CSV export for full precision.

Each category has an independently fitted detector and threshold. Image and pixel AUROC are unweighted category means. Recall and false alarm rates in the overview pool test counts across categories. Never compare raw distances between detectors.

```powershell
.venv/Scripts/python.exe atlas.py $env:ATLAS_ROOT --category all --out artifacts/benchmark
.venv/Scripts/python.exe benchmark.py $env:ATLAS_ROOT
.venv/Scripts/python.exe -m unittest test_benchmark -v
```

Run `python check_dashboard.py` with Chrome and Playwright installed to test links, category filters and the desktop and mobile layouts. Keep the generated `Benchmark` folder together when moving the report. The saved models live in `artifacts/benchmark/<category>/model.pt`. To score a new image, use the original single-image command with `--out artifacts/benchmark --category <category>`.

The [category table](../reports/categories.csv), [per-defect breakdown](../reports/defects.csv), [test predictions](../reports/predictions.csv) and [summary](../reports/benchmark.json) contain numerical results without images. The original bottle model and viewer are separate.

## Experiment 03 · PatchCore and the 499 misses

Open `Lab/index.html` to inspect the 1,725 test cases offline. Choose **Miss analysis** to follow individual errors back to the paired predictions. In **Inspect**, select either model, drag to rotate the surface and enable the ground truth overlay. Height represents within-image anomaly intensity. A raised region does not indicate physical depth.

PatchCore recovered 284 of 499 baseline misses and lost 55 prior detections. This yields 988 of 1,258 defects detected (78.5% recall), up from 759 (60.3%). False alarms increased from 36 to 41 among 467 normal images. Mean image AUROC increased from 0.9085 to 0.9371. Mean pixel AUROC declined from 0.9685 to 0.9644.

The same normal fit and calibration images and the same 95% cutoff rule were used throughout. This CPU implementation adapts [PatchCore](https://arxiv.org/abs/2106.08265) to the frozen ResNet-18. It averages 3 by 3 neighborhoods in layers 2 and 3, resizes to a 28 by 28 grid and concatenates features. Each category uses 32 random shards with 64 greedy farthest-first selections each on a seeded 32-dimensional projection. Exact nearest-neighbor scoring uses the original 384-dimensional descriptors. The image score reweights the largest nearest distance using nine support patches. Localization uses smoothed patch distances. Image thresholds therefore do not correspond to a particular heatmap color.

See [paired outcomes](../reports/comparison/cases.csv), [all 499 misses](../reports/comparison/misses.csv), [category metrics](../reports/comparison/categories.csv), [defect types](../reports/comparison/defects.csv) and [mask size groups](../reports/comparison/size.csv). Peak location uses the maximum smoothed response against the mask at 224 by 224. The 3D preview downsamples these maps for display only. The held-out images have informed this analysis. Use fresh data for a confirmatory benchmark after tuning.

After Experiment 02, run these commands to regenerate the models, audit, viewer and tests. The local HTML and image assets stay out of Git.

```powershell
.venv/Scripts/python.exe patchcore.py $env:ATLAS_ROOT
.venv/Scripts/python.exe lab_export.py --root $env:ATLAS_ROOT
.venv/Scripts/python.exe -m unittest test_atlas test_benchmark test_patchcore -v
```

For an optional offline UI test, use `python check_lab.py` with Playwright and Chrome installed. The compact export uses smaller previews for private hosting. Inter and DM Mono license files are included alongside their fonts.

## How the baseline works

1. Sort the official normal training files, shuffle indices with seed 42 and hold out 20% rounded up for calibration (at least 19). This gives 167 fitting images and 42 calibration images for bottles.
2. Resize to 224 × 224 and normalize with the ImageNet mean and standard deviation. A frozen, pretrained ResNet-18 extracts visual features. The first three residual stages are aligned on a 28 × 28 grid. A seeded subset of 96 channels describes each location.
3. Fit a separate multivariate Gaussian at each grid location. Add 0.01 to each covariance diagonal before inversion. The model learns these patch distributions on the CPU. There is no backbone fine-tuning.
4. Measure each patch's Mahalanobis distance from the corresponding normal distribution. Upsample the distance map, smooth with a Gaussian of standard deviation 4 pixels and use the maximum as the image score. The color scale is shared across images.
5. Take the 41st smallest of 42 normal calibration scores as the cutoff, using the one-sided split-conformal rank for a nominal 5% false alarm rate. Flag scores strictly above it. The nominal level relies on exchangeable normal examples. A distribution shift can invalidate it.
6. Save and reload the model before scoring the official test images. Labels and masks enter only during evaluation. Pixel AUROC pools pixels across all test images, with all-zero masks for normal images and nearest-neighbor resizing for defect masks. It is a reduced-resolution metric.

This is a [PaDiM-inspired approach](https://arxiv.org/abs/2011.08785) with a custom grid, feature selection and calibration protocol. Scores are distances. Bright pixels show where extracted features differ from the learned pattern. They do not establish the cause of a defect.

## Outputs

- `reports/inventory.csv` records the full dataset counts and `reports/bottle.json` preserves the first run.
- `artifacts/bottle/model.pt` holds the fitted statistics, feature indices and cutoff. It requires the same ResNet-18 weights at inference.
- `artifacts/bottle/split.json`, `predictions.csv`, `metrics.json` and `heatmaps.npz` record the split, scores and evaluation.
- `Defect-Atlas.html` is the offline viewer. Generated data, weights and visual examples are excluded from Git.

## Data and attribution

[MVTec AD](https://www.mvtec.com/research-teaching/datasets/mvtec-ad) © 2019 MVTec Software GmbH. P. Bergmann, M. Fauser, D. Sattlegger and C. Steger, *MVTec AD — A Comprehensive Real-World Dataset for Unsupervised Anomaly Detection*, CVPR 2019. The dataset and the resized images, heatmap overlays and masks in the local report are provided for noncommercial use under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The downloaded archive includes the original license and readme.
