# Satellite Remote Sensing Dataset for Reservoir Water Level Estimation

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

## Monthly study overview
This directory contains monthly Sentinel-1 radar and Sentinel-2 optical imagery extraction workflows and numerical satellite observations for six reservoirs. Reservoir measurements are maintained separately in the companion reservoir dataset.

## Study area
Dam coordinates (WGS84; reference points for locating reservoir polygons):

| Reservoir | Country | Latitude | Longitude |
|---|---|---:|---:|
| Tarbela | Pakistan | 34.08970 | 72.69698 |
| Mangla | Pakistan | 33.14179 | 73.64290 |
| Chashma | Pakistan | 32.43677 | 71.38021 |
| Gobind Sagar (Bhakra) | India | 31.38855 | 76.53720 |
| Pong | India | 31.99344 | 76.05174 |
| Ranjit Sagar | India | 32.48447 | 75.76540 |

Storage reservoirs were selected because water extent and shoreline variation provide information about stored water levels.

## Sources and selection rationale
- [Sentinel-1 GRD](https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S1_GRD): C-band SAR, useful through clouds and independent of daylight. IW mode, descending passes, VV for imagery; VV and VH required for indices. Backscatter in dB.
- [Sentinel-2 harmonized L1C](https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S2_HARMONIZED): top-of-atmosphere optical reflectance, useful for visible shorelines and spectral water discrimination. RGB, green and NIR bands have nominal 10 m sampling; SWIR B11 has 20 m sampling. Reflectance is not atmospherically corrected surface reflectance.
- [Cloud Score+](https://developers.google.com/earth-engine/datasets/catalog/GOOGLE_CLOUD_SCORE_PLUS_V1_S2_HARMONIZED): pixel-level optical quality screening. Scene cloud percentage <80 and cs_cdf >=0.55; these are operational thresholds, not independently optimized.
- [HydroLAKES](https://www.hydrosheds.org/products/hydrolakes): fixed reference polygons for consistent spatial aggregation. The script selects the nearest polygon within 15 km of each dam from the Earth Engine community asset.
- [Google Earth Engine](https://earthengine.google.com/): server-side filtering, compositing and reduction, avoiding bulk native-resolution downloads.
- [Federal Flood Commission](https://ffc.gov.pk/) and [Central Water Commission](https://cwc.gov.in/): observed reservoir levels from the companion reservoir dataset.

## Temporal and spatial processing
S1: October 2014?December 2025 (135 months/site). S2: July 2015?December 2025 (126 months/site). Each sensor is independently composited using the pixelwise monthly median. Monthly aggregation reduces extraction cost and some transient noise; sensors are not necessarily acquired on the same day. The reference polygon bounding box is expanded to a square with 4 km added to its longest dimension. Each site uses a fixed UTM grid (zone 43N), cached in grid.json. The default image is 256 x 256 pixels; effective ground sampling is square side length / 256, varies by reservoir, and is not native Sentinel resolution. Numerical reductions use 30 m scale within the reference polygon, not the full image square.

## Image resolution and computational trade-offs
Sentinel-1 IW GRD has nominal 10 m pixel spacing for the high-resolution product; pixel spacing is not equivalent to independent spatial resolving power. Sentinel-2 RGB and NIR bands have 10 m sampling and SWIR B11 has 20 m sampling. Exported PNG dimensions are 256 x 256, not a fixed 10 m ground resolution. For a square footprint of width L metres, exported ground sampling is L/256 metres per pixel. For example, a hypothetical 25.6 km footprint yields 100 m/pixel. Actual site-specific values depend on the cached grid metadata.

The 256-pixel grid was chosen as an operational compromise between extraction cost, storage, CPU processing and preservation of broad reservoir geometry. Downsampling may obscure narrow channels, small shoreline changes and mixed land-water pixels. Higher-resolution exports may preserve more spatial detail but cannot recover information beyond native sensor resolution. A 512 x 512 image has four times as many pixels as a 256 x 256 image; this is a pixel-count comparison, not a measured runtime ratio. Numerical indices are calculated separately at 30 m scale, not from the visualization PNGs. The custom CNN experiments additionally resize images to 64 x 64, which may further reduce spatial detail. No controlled resolution ablation has yet been performed, so 256 x 256 should not be described as empirically optimal.

## Imagery
Each accepted observation produces an 8-bit RGB visualization, a threshold-derived water mask, a valid-pixel mask and JSON metadata. S1 VV is stretched from -25 to 0 dB and replicated across RGB channels; S2 B4/B3/B2 are stretched from 0 to 3000 digital units with gamma 1.3. Water is blue, other valid pixels black, invalid pixels gray in processed masks. S1 water criterion VV < -15 dB; S2 green > SWIR (equivalent to positive MNDWI for positive denominator). At least 90% of the square must be valid. The processed water masks are heuristic, not independent ground truth. Valid masks encode valid pixels as white (255) and invalid pixels as black (0); an entirely white valid mask is expected for complete coverage. See [imagery](imagery/README.md).

## Numerical parameters
| Feature | Definition | Rationale |
|---|---|---|
| S1 VV | Area-weighted mean VV (dB) | Smooth water often produces low co-polarized return |
| S1 VH | Area-weighted mean VH (dB) | Complementary cross-polarized scattering |
| S1 water area | Area with VV < -15 dB (km?) | Proxy for reservoir extent |
| S2 NDWI | (B3-B8)/(B3+B8), area-weighted mean | Green/NIR water contrast |
| S2 MNDWI | (B3-B11)/(B3+B11), area-weighted mean | Green/SWIR water contrast |
| S2 water area | Area with MNDWI > 0 (km?) | Optical extent proxy |

Ratios are dimensionless; zero denominators are masked. Means use valid pixel area as denominator. Water area is not extrapolated to missing pixels. At least 90% of the reference polygon must be valid for indices; rejected values remain missing. Image and index acceptance differ because their footprints, bands and grids differ. S1 imagery requires VV only whereas indices require VV and VH. See [indices](indices/README.md).

## Dataset statistics

| Quantity | Count |
|---|---:|
| Reservoir-month rows | 810 |
| Scheduled sensor-month observations | 1566 |
| Accepted S1 / S2 imagery (quality log) | 790 / 687 |
| Accepted S1 / S2 indices | 665 / 700 |

The `available_date` field is the first day of the following month. Reservoir measurements are available separately in [the reservoir dataset](../reservoir/README.md). Synchronized labels and experiment splits are outside the scope of this directory.

## Reproduction
See [scripts](scripts/README.md). The imagery itself is regenerated rather than stored in Git. Extraction requires an authorized Earth Engine project. Scripts preserve the original scientific settings with portable project/output configuration and renamed imports.

## Limitations
Monthly median imagery is not an instantaneous observation. Fixed HydroLAKES polygons may omit changing shorelines or include non-reservoir water. Threshold masks can misclassify terrain shadows, vegetation or turbid water. Optical cloud screening and archive coverage vary. The reduced image grid sacrifices fine spatial detail. The imagery and indices use different spatial supports. Missing observations are not fabricated. Future forecasting requires availability-aware alignment.