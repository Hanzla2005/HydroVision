# Phase 1 model working and documented settings

## Baselines
- Persistence: repeat the observed forecast-origin value for all three leads.
- Climatology: historical seasonal statistics fitted exclusively on training observations. The supplied execution summary does not establish every seasonal smoothing/fallback parameter.

## Machine learning
LightGBM and XGBoost build ensembles of decision trees to minimize regression error. Separate endpoint boosters predict days 3, 7 and 21 within each pooled country/parameter group. Absolute error is the training objective; C4 applies station-specific label weights. The maximum is 55 boosting rounds; validation selects the stopping round. Actual selected rounds range from 16 to 55; 45 of 96 heads reached the cap. See [statuses.csv](statuses.csv) for all actual rounds. Full depth, leaf, regularization and learning-rate settings for these trees are not established by the available execution summary; do not substitute settings from the older 20-point experiment.

## Deep learning

| Setting | LSTM | N-BEATS |
| --- | --- | --- |
| Lookback | 30 days | 30 days |
| Forecast | 3, 7, 21 | 21-position output supervised at 3, 7, 21 |
| Architecture | Hidden size 24 | Three residual backcast/forecast blocks; hidden width 64 |
| Input | Scaled readings, mask, age, station identity; upstream context in C3 | Scaled univariate history; no upstream features |
| Loss | Absolute error | Absolute error |
| Optimizer | Adam | Adam |
| Learning rate | 0.003 | 0.003 |
| Batch size | 512 | 512 |
| Epoch cap | 14 | 14 |
| Patience | 4 | 4 |

LSTM processes the historical sequence one day at a time and predicts changes from the origin reading in scaled units. N-BEATS subtracts each block's backcast from its input residual and adds its forecast contribution to the output. The generic blocks are not automatically interpretable as trend or seasonality.

Both use seed 42 and every fifth eligible training origin. Validation and test retain all eligible origins. C4 loss weights affect training only. The validation selection criterion gives equal weight to stations and leads after dividing MAE by a fixed training scale. All actual selected epochs (1–14) appear in statuses.csv; six of 32 neural fits reached the epoch cap.

No exhaustive hyperparameter grid search was performed in this completed phase.

References: [N-BEATS original paper](https://arxiv.org/abs/1905.10437), [PyTorch LSTM documentation](https://docs.pytorch.org/docs/stable/generated/torch.nn.LSTM.html).

Source: supplied December 13 RESULTS.md, statuses.csv and README_LSTM_NBEATS.md. These are descriptions of the executed run, not proposed settings for Phase 2.
