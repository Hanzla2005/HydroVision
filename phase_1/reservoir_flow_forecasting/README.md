# Experiment 1 — Reservoir Flow and Water-Level Forecasting

## Objective and status

Evaluate reservoir-only historical observations for daily 3-, 7- and 21-day forecasts, quantify degradation with forecast horizon and compare chronological, retrospective, spatial and cross-station designs. This is the **completed initial experimental snapshot for supervisor discussion**, not a claim of optimized final deployment performance.

- 20 stations: 3 India (CWC), 17 Pakistan (FFC).
- 40 target series: 17 upstream and 17 downstream discharge (cusecs), 6 water levels (metres). Water level is not storage volume.
- 618,732 daily series records; 513,238 accepted observations (82.95%). India: 2001–2022; Pakistan: 1982–2025.
- 11 configuration variants / 13 runs including three expanding-window folds; 13 model families.
- 51 applicable country/parameter/run groups; original G has no held-out Pakistani water-level station and is N/A for that target.
- 153 selected ML fits (306 candidate trials), 306 selected DL fits (612 candidate trials). No weather or satellite inputs.

## Dataset and preprocessing

[Reservoir source dataset](../../dataset/reservoir/) · [Exact input workbook fingerprints](results/source_hashes.csv). The source worksheets were audited, duplicate station-date readings resolved conservatively, unresolved conflicting values and text markers left missing, suspect readings quarantined, Pakistani water levels converted from feet to metres. No fabricated targets. Source unit inconsistencies and unresolved NIL/NR markers remain limitations.

## Experiment design

30 historical days; at least 21 observed input days, observed forecast origin and actual endpoint targets. Direct multi-step forecasts up to 21 days (7 for A). Exact endpoints and cumulative periods are evaluated. [Full split definitions and sample counts](configurations.md).

C is the primary chronological simulation: India train 2001–2015, validation 2016–2018, test 2019–2022; Pakistan train 1982–2012, validation 2013–2018, test 2019–2025. Retrospective A/A21/B/D_original/E_original use future-period training relative to some tests; F intentionally randomizes overlapping windows. Do not interpret these as prospective forecasts. G adds unseen-station testing and H adds historical same-country context (not a verified upstream network).

## Models and settings

Baselines: Persistence, Climatology, Linear Trend, Ridge. ML: Random Forest, XGBoost, LightGBM. DL: LSTM, GRU, TCN, N-BEATS, DLinear, PatchTST (compact implementations). [Hyperparameters and training protocol](hyperparameters.md).

## Primary results — Configuration C

Selection by validation station-macro endpoint MAE. Independent initial test metrics below are station-macro averages, not pooled errors. MAE in metres for level, cusecs for flow.

| Target | Validation-selected model | MAE day 3 | MAE day 7 | MAE day 21 | NSE day 3 | NSE day 7 | NSE day 21 |
|---|---|---:|---:|---:|---:|---:|---:|
| India level | LightGBM | 0.400 | 0.716 | 2.030 | .993 | .978 | .835 |
| Pakistan level | XGBoost | 0.719 | 1.343 | 3.338 | .829 | .708 | .491 |
| Pakistan upstream | LightGBM | 9,135 | 13,265 | 20,368 | .708 | .569 | .307 |
| Pakistan downstream | N-BEATS | 10,958 | 16,098 | 23,696 | .640 | .458 | .137 |

Forecast accuracy declines with horizon. N-BEATS has 15 overall validation wins across 51 groups; simple baselines remain competitive (linear trend for short-horizon levels, climatology for long-horizon discharge). No statistically significant superiority is asserted.

[All 7,748 combined macro metric records](results/by_configuration/) · [C metrics](results/configuration_C_metrics.csv) · [Validation winners across all groups](results/validation_winners.csv) · [Results guide and limitations](results/README.md).

## Evaluation and leakage

MAE and RMSE measure error; NMAE = 100 × MAE / absolute observed mean; NSE compares squared error against the observed mean; KGE combines correlation, variability and mean ratios; bias = mean(prediction − observation); skill = 1 − MAE / persistence MAE. Undefined denominators yield missing metrics. High-flow MAE uses a training-only 95th-percentile threshold. Metrics calculated in original units, averaged across stations within country and parameter; macro skill need not equal skill calculated from macro MAE.

[Leakage controls and audit scope](leakage_audit.md). Train-only feature fitting, causal input imputation and validation-only selection are implemented; split-level leakage in retrospective/random designs is intentional or explicitly acknowledged. The full independent pipeline audit is not complete.

## Reproduce

See [scripts](scripts/README.md) and [requirements](requirements.txt). Put exact source workbooks into data/raw; run stages 01–07 in order. Stage 06 uses the fixed script (handles G N/A). Existing local results remain unchanged. Published scripts are archived from the executed versions, not rerun on GitHub.

## Deferred work

Stage 08 lookback ablation stopped after four C/India level validation runs because a station lost all eligible common validation origins. [Partial observations](results/lookback_partial.md) are not a completed ablation or grounds for changing the primary model. Extended tuning, training-size ablation, multiple seeds and peak timing analysis are deferred pending supervisor review.
