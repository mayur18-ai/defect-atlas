# Defect Atlas model comparison

**PatchCore found 229 more defective images overall, at the cost of five more false alarms.** It improved recall from 60.3% to 78.5% across 15 MVTec AD categories. Keep both detectors available for review. The result varies enough by product that a blanket switch would lose useful detections.

## Matched test results

| Measure | Baseline | PatchCore |
| --- | ---: | ---: |
| Defects found out of 1,258 | 759 | 988 |
| Missed defects | 499 | 270 |
| False alarms out of 467 | 36 | 41 |
| False alarm rate | 7.7% | 8.8% |
| Mean image AUROC | 0.9085 | 0.9371 |
| Mean pixel AUROC at 224 × 224 | 0.9685 | 0.9644 |

Each category has equal weight in the AUROC averages. Recall and false alarm rates pool image counts. The slight decline in pixel AUROC means that better image detection did not consistently improve localization.

## What happened to the 499 misses?

PatchCore recovered **284 of 499** previously missed defects. Both models missed 215. PatchCore also missed 55 defects the baseline caught, bringing its total to 270. Among normal images, it cleared 22 old false alarms and introduced 27 new ones.

**Small defects remain difficult.** PatchCore recovered 94 of 242 misses where annotations covered less than 1% of the resized image, compared with 190 of 257 for larger defects. The size difference may also reflect the mix of products and defect types.

**Detection and localization can disagree.** Of the 284 recovered images, the strongest smoothed response fell inside the reference mask on 233. Inspect the other 51 before relying on the heatmaps to guide repairs. A peak inside the mask does not establish that the whole region was segmented correctly.

## Where to inspect first

- **Pills.** The baseline missed all 26 cracks and 24 scratches. PatchCore found 9 cracks and 15 scratches. Open the recovered crack sample 004 and toggle between model maps.

- **Zippers and cables.** PatchCore recovered 60 zipper defects and 52 cable defects. It lost one prior zipper detection and no cable detections.

- **Screws and grids.** Each category lost 12 detections on balance. On screws, 12 of the 25 regressions involved a manipulated front.

## Method and next experiment

Both models used a frozen ResNet-18 and the same 2,893 normal fitting images, 736 normal calibration images and 1,725 held-out test images. Each cutoff used the same 95% split-conformal rule. The baseline models normal features at each image location. This compact [PatchCore variant](https://arxiv.org/abs/2106.08265) uses 2,048 representative patches per category selected by approximate greedy sampling. It scores the largest nearest-neighbor distance with nine-neighbor support weighting.

Test higher-resolution patch descriptors on a separate development split for fine scratches and cracks. Compare the two models at a matched false alarm budget before deciding which one to use. The existing test set has already informed this analysis, so reserve fresh data for confirmation.

Source data from [MVTec AD](https://www.mvtec.com/research-teaching/datasets/mvtec-ad), Bergmann et al., CVPR 2019. © 2019 MVTec Software GmbH, CC BY-NC-SA 4.0. Findings are from the local Defect Atlas comparison.
