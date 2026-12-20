# Phase 2 — Satellite reservoir-level estimation

Completed 20 December 2026. Six reservoirs, two independent sensor experiments and six model families per sensor. The target is the **measured water level in metres on the acquisition date**. Future discharge and level forecasting are separate experiments.

## Results

The table reports mean absolute error (MAE) in metres, averaged equally across six reservoirs. Lower is better. We selected Ridge regularization by validation MAE separately within each site, sensor and feature set.

| Feature set | S1 validation | S1 test | S2 validation | S2 test |
|---|---:|---:|---:|---:|
| Monthly climatology | 6.873 | 4.865 | 7.282 | 5.125 |
| Monotone water-area curve | 2.854 | 3.127 | 3.009 | 3.020 |
| ResNet-18 + Ridge, 224 px | 2.292 | 2.308 | 3.198 | 4.671 |
| ResNet-18 + Ridge, 448 px | 2.067 | 2.105 | 2.452 | 3.954 |
| Image + area and coverage, 224 px | 1.741 | 2.462 | 1.857 | 2.838 |
| **Image + area and coverage, 448 px** | **1.641** | **2.256** | **1.627** | **2.334** |

The combined 448 px model had the lowest macro validation error for both sensors. On the radar test set, image-only 448 px achieved a lower MAE of 2.105 m. We retain the validation choice. Performance varied by reservoir. At Bhakra, the combined optical model scored 5.28 m against 4.63 m for climatology.

## Data and chronological split

The expanded 30 m archive contained 8,958 site-level acquisition candidates. Of these, 4,276 passed the 90% valid-square threshold, 4,676 failed coverage and six encountered extraction errors. Each accepted acquisition has a visualization, a water mask and a validity mask. These describe one observation.

Quality screening matched 3,092 acquisition records to same-date levels. We retained one observation per site, sensor and day, prioritizing valid buffered-reservoir coverage, then valid square coverage, then observation ID. This yielded 3,038 sensor-day samples. The two sensors share only 139 labelled site-days, so we evaluated each separately.

| Sensor | Train | Validation | Test | Total |
|---|---:|---:|---:|---:|
| Sentinel-1 radar | 992 | 173 | 344 | 1,509 |
| Sentinel-2 optical | 822 | 200 | 507 | 1,529 |
| Both sensor experiments | 1,814 | 373 | 851 | 3,038 |

| Reservoirs | Train through | Validation | Test |
|---|---|---|---|
| Tarbela, Mangla, Chashma | 2021 | 2022 | 2023–2025 |
| Bhakra (Gobind Sagar), Pong, Ranjit Sagar (Thein) | 2019 | 2020 | 2021–2022 |

Pakistan levels were converted from feet to metres. Indian levels were recorded in metres. The local Indian workbook matched the repository dataset but its fingerprint differs from that reported in Reservoir Experiment Phase 2. The observation time and satellite overpass can differ within a day.

## Method

- **season** uses the training median for the calendar month with an overall training median fallback.
- **area_curve** uses increasing isotonic regression with clipped out-of-range predictions. Visible water area is the count of blue water-mask pixels multiplied by 0.0009 km².
- **img224 / img448** use RGB visualizations resized to the indicated square input size. A frozen ImageNet ResNet-18 on an NVIDIA Quadro P5000 produced 512 features per image. We standardized these and fitted PCA on training data only, retaining up to 12 components.
- **mix224 / mix448** append visible water area, valid reservoir-region fraction and valid square fraction to the image components. The six physical indices from the monthly study were unavailable at acquisition frequency.
- We standardized each regression input on training data and compared Ridge alpha values 1, 10 and 100. The suffix in the CSV choice column records the selected alpha. A corrected acquisition-ID join was verified before calculating the reported results.

## Results archive

- [Macro validation and test MAE](macro_metrics.csv) — 12 sensor and model combinations.
- [Per-reservoir scores and selected configurations](level_scores.csv) — 72 records. The nval and ntest columns repeat across models using the same observations.
- [Sample counts by reservoir and sensor](split_counts.csv) — 12 chronological splits.

All 72 selected configurations, validation errors and test errors were checked against saved local predictions. This archive contains aggregate results. Raw gauge labels, imagery, embeddings and checkpoints are excluded.

## Interpretation

The [original monthly study](../../phase_1/satellite_reservoir_level_estimation/) used 484 paired reservoir-months and month-end labels. Different observation dates, sensor requirements and splits prevent a direct improvement claim. Radar and optical scores here also cover different dates. Repeated passes are temporally dependent. This experiment alone cannot establish future forecasting skill.
