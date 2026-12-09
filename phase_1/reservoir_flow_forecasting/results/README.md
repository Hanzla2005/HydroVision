# Initial experimental results

All 7,748 combined macro evaluation rows are preserved in [by_configuration](by_configuration/), split by configuration ID (D contains three folds). Each includes validation and test, model, exact/cumulative horizon, number of stations and observations, MAE, RMSE, NMAE_pct, NSE, KGE, bias, persistence skill and high-flow MAE. [Configuration C](configuration_C_metrics.csv) is also available separately. Values are station-macro averages; missing metrics are intentional where undefined. A has no Day-21 output; G Pakistan level is N/A.

[Validation winners](validation_winners.csv) records one model per applicable group, chosen without test-based selection. [ML tuning](machine_learning/tuning.csv) and [DL tuning](deep_learning/tuning.csv) retain all candidate settings and actual scores. [Leakage audit](../leakage_audit.md) links available fit evidence. [Partial lookback](lookback_partial.md) is not a completed comparison.

The source tables are user-provided local results, archived as CSV text; the combined table is partitioned without changing its rows. Full station-wise metrics, per-origin predictions, all learning curves, trained checkpoints and full split-audit outputs remain local; this is the supervisor-review snapshot, not a full binary artifact backup.
