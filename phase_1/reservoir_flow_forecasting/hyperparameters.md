# Model hyperparameters and training protocol

Shared 30-day window with observation masks; within-window causal forward fill, train-only median for leading gaps; flow log1p, level identity; train-only standardization; residual forecasts relative to persistence for fitted models. Models grouped by country and parameter. H adds same-country historical context. Seed 42. Metrics use original units.

## Baselines

Persistence: latest observed value. Climatology: training target-date seasonal statistics with fallback. Linear Trend: recent history extrapolation. Ridge: alpha candidates 0.1, 1, 10, 100, 1000; unpenalized intercept; validation endpoint MAE selection.

## ML

| Model | Candidate 1 | Candidate 2 |
|---|---|---|
| Random Forest | 80 trees, depth 10, min leaf 8 | 120 trees, depth 16, min leaf 5 |
| XGBoost | 180 trees, depth 4, LR .07, lambda 3 | 300 trees, depth 6, LR .04, lambda 5 |
| LightGBM | 180 trees, depth 6, leaves 31, LR .07, min child 30, lambda 3 | 300 trees, depth 8, leaves 63, LR .04, min child 40, lambda 5 |

RF max_features .7; XGBoost subsample and colsample .9. Lead-conditioned regression (lead / 21), max 120,000 train origin-lead pairs per group, balanced across leads. Four CPU threads. Full validation and test origins. [Exact candidate results and selections](results/machine_learning/tuning.csv).

## DL

| Model | Candidate 1 | Candidate 2 |
|---|---|---|
| LSTM | width 32, layers 1, dropout .1, LR .001 | width 64, layers 2, dropout .15, LR .0005 |
| GRU | width 32, layers 1, dropout .1, LR .001 | width 64, layers 2, dropout .15, LR .0005 |
| TCN | width 32, blocks 3, dropout .1, LR .001 | width 48, blocks 4, dropout .15, LR .0005 |
| N-BEATS | width 64, blocks 2, dropout .1, LR .001 | width 128, blocks 3, dropout .1, LR .0005 |
| DLinear | kernel 7, LR .003 | kernel 15, LR .001 |
| PatchTST | width 32, layer 1, dropout .1, patch 6, stride 4, LR .001 | width 48, layers 2, dropout .15, patch 10, stride 5, LR .0005 |

Compact architecture variants, not exact published implementations. AdamW, masked Huber loss, weight decay .0001, batch size 256, 20 epochs maximum, patience 5, 12,000 training origins cap, 4,096 early-stop validation origins cap, full final validation and testing; CPU, four threads. [Actual candidate settings, best epochs and selection flags](results/deep_learning/tuning.csv).

Model family selection uses validation macro endpoint MAE; test results are descriptive. Different training budgets are a limitation of cross-family comparison. No multiple-seed uncertainty analysis has been performed.
