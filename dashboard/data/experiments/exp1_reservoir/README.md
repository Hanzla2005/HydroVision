# Phase 2 — Optimized reservoir and discharge forecasting

**Completed: 14 December 2026 — 112/112 experimental cells.**

[Download the full experiment report (PDF)](HydroVision_Phase_2_Experiment_Report.pdf)

21 stations, 41 target series, four target groups, four configurations, seven models and Day 3/7/21 forecast horizons. Phase 1 remains unchanged.

| Configuration | Design |
|---|---|
| C1 | All-month chronological own history |
| C2 | June–September strict windows |
| C3 | Upstream-aware, 20 edges, one-day availability lag |
| C4 | Training-only extreme-event weights 1/3/5 at q90/q95 |

Baselines: Climatology, Anomaly Persistence, Ridge Regression. ML: LightGBM, XGBoost. DL: LSTM, N-BEATS. Simple Persistence removed from active comparison. Five metrics: MAE, RMSE, NMAE, KGE, high-tail MAE.

## Results
112 completed cells; 336 grid candidates; 80 selected parameter settings; 672 validation/test group records. LightGBM has the lowest held-out MAE in 30 of 48 group/configuration/lead comparisons, XGBoost 9, Climatology 8, LSTM 1. Climatology leads both discharge groups at Day 21 in every configuration. C4 lowers high-tail MAE in 48/60 learned-model comparisons with C1 but overall MAE in only 12/60. These are descriptive test comparisons, not validation-based selections.

| C1 Day-21 test minimum | Model | MAE |
|---|---|---:|
| Pakistan upstream | Climatology | 15,240 cusecs |
| Pakistan downstream | Climatology | 18,052 cusecs |
| Pakistan level | XGBoost | 2.620 m |
| India level | LightGBM | 1.613 m (provisional) |

## Archive
- [Experiment report](HydroVision_Phase_2_Experiment_Report.pdf): full methodology, literature references, hyperparameter grids, five metrics, results and Phase 1 comparison.
- [Group metrics](macro_metrics.csv): all 672 records.
- [Grid search](grid_search.csv): all 336 trials.
- [Learned model status](learned_status.csv): 64 completed ML/DL cells.
- Station-wise metrics (6,888 records) remain available in the experiment workspace, not included in this repository snapshot.

Limitations: Indian input fingerprint differs from Phase 1; 55,236 negative test discharge predictions remain unclipped; compact search, single seed, repeated test period. C2 has a different evaluation cohort; C3/C4 are independently tuned. Full details in report. Raw data and trained checkpoints are not included.
