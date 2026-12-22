# Satellite dataset | Sentinel-1 and Sentinel-2 reservoir observations

## Acquisition-level imagery for Phases 2 through 4

[Original Earth Engine downloader](scripts/hydrovision_acquisition_images_roi.py) ? [Experiment records](../../Satellite%20Experiment/)

Run from the repository root with an authorized Google Earth Engine project. Replace YOUR_PROJECT_ID with your project ID. The short test restricts acquisition to November 2022. Give the full run a separate output directory.

```bash
python -m pip install -r dataset/satellite/requirements.txt
python dataset/satellite/scripts/hydrovision_acquisition_images_roi.py --project YOUR_PROJECT_ID --test --sites Chashma --sensors S1 --output satellite-test
python dataset/satellite/scripts/hydrovision_acquisition_images_roi.py --project YOUR_PROJECT_ID --start 2014-10-01 --end 2026-01-01 --scale 30 --minimum-coverage 0.90 --roi-buffer-metres 1500 --output "Datasets/Satellite Dataset/Expanded_Satellite_Images_30m_ROI"
```

The end date is exclusive. The study used S1 and S2 separately at six reservoirs. Each accepted acquisition has a visualization, a processed water image, a validity mask and metadata. The exported grid is 30 metres per pixel. Coverage is evaluated over the square and water masks use a buffered HydroLAKES region. Check candidate_manifest.json and quality_log.csv for acquisition and coverage details. The original inventory was approximately 12.27 GB. Current source availability can change the output. Keep generated imagery local.

Original downloader SHA-256: `a4a8106175ba069bf1d23dbd4ea72f364be44a805c50b76559343ddccefda718`

## What the archive contains

Each observation represents one acquisition over one reservoir. Keep sensor IDs separate when joining same-day observations. The 30 m grid gives each pixel an area of 900 square metres. Image dimensions vary by reservoir. The 224 and 448 pixel inputs are created later for ResNet-18.

| Reservoir | S1 stored | S2 stored |
|---|---:|---:|
| Bhakra (Gobind Sagar) | 270 | 656 |
| Chashma | 300 | 400 |
| Mangla | 294 | 376 |
| Pong | 568 | 286 |
| Ranjit Sagar | 298 | 277 |
| Tarbela | 294 | 257 |
| Total | 2,024 | 2,252 |

The [quality log](imagery/quality_log.csv) records 8,958 candidates. Of these, 4,276 passed, 4,676 had insufficient coverage and six returned server errors. See the [file guide](imagery/README.md) and [extraction instructions](scripts/README.md).

## From observations to experiments

The [label audit](../../Satellite%20Experiment/01_audit/satellite_labels.csv) identifies 3,092 eligible observations after matching gauge levels. Keeping the best buffered-region coverage per reservoir, sensor and day, then breaking ties by square coverage and observation ID, left [3,038 labelled samples](../../Satellite%20Experiment/Phase%203/samples.csv). S1 and S2 overlap on 139 reservoir-days. The samples include training, validation and evaluation rows.

[Phase 2](../../Satellite%20Experiment/Phase%202/) estimates same-day levels. [Phase 3](../../Satellite%20Experiment/Phase%203/) adds spatial features and tests gauge delays. [Phase 4](../../Satellite%20Experiment/Phase%204/) forecasts levels with delayed gauges. The historical replay assumes a delivery delay. The archive cannot establish actual operational delivery times.
