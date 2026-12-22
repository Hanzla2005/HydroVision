# Satellite Experiment

HydroVision estimates reservoir water levels from Sentinel imagery at Tarbela, Mangla, Chashma, Bhakra, Pong and Ranjit Sagar.

| Study | Observation unit | Results |
|---|---|---|
| [Phase 1 ? Original monthly study](../phase_1/satellite_reservoir_level_estimation/) | Paired monthly composites | 484 common reservoir-months |
| [Phase 2 ? Expanded acquisition study](Phase%202/) | Separate Sentinel-1 and Sentinel-2 observations | 3,038 labelled sensor-days after quality screening and same-sensor daily deduplication |
| [Phase 3 ? Spatial features and gauge delays](Phase%203/) | Six reservoirs for estimation and three for forecasting | [Sensor scores](Phase%203/sensor_macro.csv), [delay comparisons](Phase%203/delay_macro.csv) |
| [Phase 4 ? Fresh-image updates](Phase%204/) | Three Pakistani reservoirs, six gauge ages and three horizons | [All 36 comparisons](Phase%204/summary.csv) |

Phase 2 reports contemporaneous level estimation. Its validation-selected combined 448 px models achieved test macro MAE of **2.256 m for radar** and **2.334 m for optical**. The two studies use different labels and evaluation dates.

## Follow the experiment

1. [Fetch the satellite observations](../dataset/satellite/README.md). The repository excludes downloaded imagery.
2. [Review the first combined experiments](Phase%202/RESULTS.md). The seven-day cross-border test increased scaled discharge error by 2.45%. The subsequent local delay study addressed a different question.
3. [Inspect the labelled splits](Phase%203/samples.csv). Each row is a reservoir, sensor and date. The value column is the gauge level in metres, area is visible water in square kilometres and role is train, val or eval. Both sensors observed 139 of the same reservoir-days. [Candidate audit](01_audit/satellite_labels.csv).
4. [Read the Phase 3 design](Phase%203/DESIGN.md) before the [follow-up](Phase%203/FOLLOWUP.md). The planned seven-day comparison missed its statistical criterion. The newer-image rule was developed afterwards.
5. [Read the Phase 4 results](Phase%204/Report.md). At 21 days of gauge delay without local discharge, a newer image reduced seven-day level MAE from 2.630 to 1.966 m. With discharge available, average improvement fell to 7.82% and error at high levels rose 12.5%. This was a historical simulation on reused dates.

## Verify the release

Run `python check_release.py` from this folder with standard Python 3. It checks archived scores and counts without downloading imagery or fitting models.

The [research runbook](Phase%202/RUNBOOK.md) and [protocol](00_protocol/P0.md) describe the original lab environment. Run training only in a separate working copy. Full replay requires historical gauge and weather inputs, local QC records, the generated 01_audit and 02_splits parquet files, Earth Engine imagery and cached or regenerated model artifacts. These dependencies are not all bundled. Repository paths use Phase 2 and Phase 3 for the original study_v1 and phase3 directories. Historical checksums refer to the original run.
