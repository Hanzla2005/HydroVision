# HydroVision research replay

Use the same F:/Hanzla layout described in [P0](../00_protocol/P0.md). Run in a separate working copy to preserve this record. Scripts regenerate derived outputs under their own directory. Inputs come from sibling 01_audit and 02_splits, including pre-existing daily QC artifacts, and the archived imagery. No source workbook edits are required. Use Python with -B and do not disable assertions. Verify the existing P0 checksum manifest rather than regenerating it over new study files.

## Environment

The default Python is F:/Hanzla/December Week 2/Experiment 1/.venv/Scripts/python.exe. The GPU commands use F:/Hanzla/Transboundary Flood Prediction/.venv/Scripts/python.exe with cached ResNet-18 weights at ~/.cache/torch/hub/checkpoints/resnet18-f37072fd.pth. TorchVision and CUDA are only required for embedding extraction and GRU training. [Package versions](versions.txt) document the CPU environment and the GPU Torch builds. Set OPENBLAS_NUM_THREADS=1, MKL_NUM_THREADS=1 and OMP_NUM_THREADS=3. LightGBM and XGBoost use two threads. The GPU was a Quadro P5000 16 GiB.

## Commands in dependency order

In this list python means the CPU executable and gpu-python the separate CUDA executable above. Use a clean working copy and stop on any nonzero exit. The generated files contain research data and must be reviewed for redistribution permissions before sharing.

1. python -B base.py produces local baselines in hydro/. The final script uses the current pandas day_of_year property, equivalent to the deprecated spelling used in the first run.
2. python -B pool.py generates pooled tree predictions. python -B sequences.py creates GRU inputs. gpu-python -B gru.py trains the five seeds. python -B combine.py joins them with matched labels and selects by validation.
3. python -B weather.py evaluates local and upstream point inputs.
4. python -B images.py area produces the water-area table. gpu-python -B images.py embed computes both frozen caches from existing PNGs. python -B sat_estimate.py evaluates level estimators. The corrected script verifies ID alignment. Do not use any earlier unsorted image results.
5. python -B fusion.py generates the matched timing and area, proxy, measured and missing-stage comparisons. python -B refine.py produces the equal-budget tree search. python -B vision.py estimates image levels from earlier years. python -B evaluate.py computes the primary results and block intervals.
6. python -B reservoir.py runs the separately declared rolling-latency experiment. python -B checks.py runs integrity checks, event-window fallback summaries, forecast metrics and intervals.
7. python -B replication.py and python -B sensitivity.py run additional historical and delivery-lag checks. python -B appendix.py checks supplementary predictions and writes the XLSX workbook. python -B publish.py regenerates the combined supervisor report and SHA-256 index.

## Controls and audit boundaries

- [Study verification](study_verification.json) includes training-independent date and label comparisons, P0 support, selection, fallback and row uniqueness. Reference outputs include validation and evaluation rows across folds. The numbers in the verification record are not independent sample counts. Use fold and role together. All reported point estimates use evaluation only.
- Model input tables are constructed from explicit histories. Never use the full audit table as a predictor. The archive contains future labels and eligibility flags. Study code preserves separate shot clocks for weather, radar, optical and gauges.
- Eligible observations use issue time 09:00 PKT, weather through t−3, and satellite delivery one day plus one hour after the last source timestamp in the primary analysis. A pass is fresh for at most 360 hours after its timestamp. For the eastern primary area and level models the fallback requires joint fresh imagery and required weather. Some exploratory standalone ablations use native tree handling of missing values instead.
- The P0 series and outage masks implement the study design. The earlier direct-vs-change control comparison did not require measuring gates or routing hydraulics. The two transfer sites use parent D/S lags 1–5. Balloki and Sulemanki have local D/S and upstream weather where applicable. This is sparse feature-based routing, not a GNN.
- Out-of-fold proxy levels are calibrated on earlier years. The downstream image branch uses 448-pixel features, area, coverage and Ridge alpha 10. The separate estimation benchmark selects alpha per site and sensor from 1, 10 and 100. Input history and physical clock constraints take priority over maximizing sample count.
- Outputs include five GRU checkpoints and cached image embeddings. Most tabular estimators are refitted by deterministic scripts and retained as predictions rather than serialized release models. No end-to-end deployment package or untouched prospective evaluation exists. Random seeds and package versions improve reproducibility but do not guarantee bitwise GPU repeatability.
- The XLSX is for inspection. Underlying precision is retained in the CSV and Parquet outputs. `scores/paired.parquet` and `scores/weather_pairs.parquet` are the principal paired tables. The numbered design documents distinguish primary and exploratory work. The report and workbook are separate files, and the combined HTML embeds the previous narrative and literature.
