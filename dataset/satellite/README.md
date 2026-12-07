# Satellite Remote Sensing Dataset for Reservoir Water Level Estimation

## Overview
This HydroVision module pairs monthly Sentinel-1 radar and Sentinel-2 optical observations with measured reservoir water levels. It supports estimation of contemporaneous monthly reservoir levels, not future flood forecasts.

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
S1: October 2014–December 2025 (135 months/site). S2: July 2015–December 2025 (126 months/site). Each sensor is independently composited using the pixelwise monthly median. Monthly aggregation reduces extraction cost and some transient noise; sensors are not necessarily acquired on the same day. The reference polygon bounding box is expanded to a square with 4 km added to its longest dimension. Each site uses a fixed UTM grid (zone 43N), cached in grid.json. The default image is 256 x 256 pixels; effective ground sampling is square side length / 256, varies by reservoir, and is not native Sentinel resolution. Numerical reductions use 30 m scale within the reference polygon, not the full image square.

## Imagery
Each accepted observation produces an 8-bit RGB visualization, a threshold-derived water mask, a valid-pixel mask and JSON metadata. S1 VV is stretched from -25 to 0 dB and replicated across RGB channels; S2 B4/B3/B2 are stretched from 0 to 3000 digital units with gamma 1.3. Water is blue, other valid pixels black, invalid pixels gray in processed masks. S1 water criterion VV < -15 dB; S2 green > SWIR (equivalent to positive MNDWI for positive denominator). At least 90% of the square must be valid. These masks are heuristic, not independent ground truth. See [imagery](imagery/README.md).

## Numerical parameters
| Feature | Definition | Rationale |
|---|---|---|
| S1 VV | Area-weighted mean VV (dB) | Smooth water often produces low co-polarized return |
| S1 VH | Area-weighted mean VH (dB) | Complementary cross-polarized scattering |
| S1 water area | Area with VV < -15 dB (km²) | Proxy for reservoir extent |
| S2 NDWI | (B3-B8)/(B3+B8), area-weighted mean | Green/NIR water contrast |
| S2 MNDWI | (B3-B11)/(B3+B11), area-weighted mean | Green/SWIR water contrast |
| S2 water area | Area with MNDWI > 0 (km²) | Optical extent proxy |

Ratios are dimensionless; zero denominators are masked. Means use valid pixel area as denominator. Water area is not extrapolated to missing pixels. At least 90% of the reference polygon must be valid for indices; rejected values remain missing. Image and index acceptance differ because their footprints, bands and grids differ. S1 imagery requires VV only whereas indices require VV and VH. See [indices](indices/README.md).

## Ground truth and dataset statistics
Monthly composites are matched to observed month-end reservoir levels in metres. Pakistan labels extend through 2025; Indian labels through 2022, with later satellite observations retained without labels. Pakistan source levels in feet are converted using 0.3048 m/ft. The available_date field denotes the first day of the following month; composites cannot be used as predictors before the month closes.

| Quantity | Count |
|---|---:|
| Reservoir-month rows | 810 |
| Scheduled sensor-month observations | 1566 |
| Accepted S1 / S2 imagery (quality log) | 790 / 687 |
| Accepted S1 / S2 indices | 665 / 700 |
| Valid month-end labels | 648 |
| Common experimentally validated samples | 484 |
| Train / validation / test | 335 / 70 / 79 |

The local validation run checked both images for readability, 256 x 256 dimensions and nonconstant pixels, and required both valid index sets and a month-end label. Chronological splits are assigned separately per reservoir (floor 70%, floor 15%, remainder test). See [ground truth](ground_truth/README.md).

## Reproduction
See [scripts](scripts/README.md). The imagery itself is regenerated rather than stored in Git. Extraction requires an authorized Earth Engine project. The supplied workbook is the existing synchronized dataset snapshot, not a new extraction. Scripts preserve the original scientific settings with portable project/output configuration and renamed imports.

## Limitations
Monthly median imagery is not an instantaneous observation; month-end labels are a temporal approximation. Fixed HydroLAKES polygons may omit changing shorelines or include non-reservoir water. Threshold masks can misclassify terrain shadows, vegetation or turbid water. Optical cloud screening and archive coverage vary. The reduced image grid sacrifices fine spatial detail. The imagery and indices use different spatial supports. Missing observations are not fabricated. Small chronological test sets limit generalization claims; future flood forecasting requires a separate availability-aware evaluation.