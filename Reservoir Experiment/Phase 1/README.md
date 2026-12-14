# Phase 1 — Reservoir and Discharge Forecasting

**Completed:** 13 December 2026 | **Status:** 96/96 model/configuration/group cells fitted and tested.

## Objective

Predict river discharge and reservoir water level from historical hydrological observations and compare the effect of monsoon-specific training, upstream connectivity and extreme-event weighting. This is the initial fixed-hyperparameter, single-seed experiment, not the later optimized experiment.

## Dataset and preprocessing

- **21 monitoring stations:** 18 in Pakistan (FFC), three in India (CWC), including Nowshera on the Kabul River.
- **41 target series:** 17 Pakistani upstream discharge, 18 Pakistani downstream discharge, three Pakistani water levels and three Indian water levels. Nowshera provides downstream discharge only.
- Daily observations: Pakistan 1982–2025; India 2001–2022. Discharge in cusecs and water level in metres (Pakistani feet converted using 0.3048).
- 528,610 accepted observations out of 634,803 series-days. Within-date selection uses earliest recorded time. Conflicting or uncertain readings remain missing; range checks are provisional.
- 30-day history; at least 21 observed input days; observed origin and all three endpoint labels. Causal carry for up to two days, then training median for inputs only. No imputed targets. Missingness and reading age supplied to compatible models.
- Direct forecasts at **Day 3, Day 7 and Day 21**. Separate pooled models by country and target parameter. Model groups do not mix metres with cusecs.

| Country | Training | Validation | Testing |
| --- | --- | --- | --- |
| Pakistan | 1982–2012 | 2013–2018 | 2019–2025 |
| India | 2001–2015 | 2016–2018 | 2019–2022 |

Origins and endpoint labels remain within their chronological split. Validation/test histories may reach into earlier blocks but not future dates. Fit transforms on training data only. Validation selects checkpoints/families; held-out test results are descriptive.

## Four experimental configurations

| ID | Configuration | What changes |
| --- | --- | --- |
| C1 | Standard chronological | All months; target's own history |
| C2 | Monsoon only | June–September for training, validation and testing; complete input window and all targets within the same monsoon year |
| C3 | Upstream-aware | C1 plus lagged historical upstream readings from 20 river-network edges across 14 potential recipient stations |
| C4 | Extreme-weighted | C1 plus training label weights 1/3/5 below q90, between q90 and q95, and at/above q95 respectively; thresholds fitted per series on training only |

C2 retains 22.0% of C1 test origins, with eligible origins June 30–September 9 in each complete season. C3 uses a one-day availability lag (not measured travel time). Pakistani parents supply downstream discharge; Indian levels enter as separate proxy features. Indian context transformations for Pakistan use the 2012 cutoff. Missing upstream context remains explicit. C3 upstream inputs apply to LightGBM, XGBoost and LSTM; the other families retain own-history inputs. C4 affects learned training losses only; baselines and the unweighted validation criterion remain unchanged.

| Configuration | Eligible training origins | Origins used by learned fits | Validation origins | Test origins |
| --- | ---: | ---: | ---: | ---: |
| C1 | 310,927 | 62,205 | 68,968 | 81,866 |
| C2 | 69,766 | 13,970 | 15,135 | 17,992 |
| C3 | 310,927 | 62,205 | 68,968 | 81,866 |
| C4 | 310,927 | 62,205 | 68,968 | 81,866 |

## Six model families

| Category | Model | Working principle |
| --- | --- | --- |
| Baseline | Persistence | Repeat the latest observed value at each future lead |
| Baseline | Climatology | Predict from training-only historical seasonal statistics |
| Machine learning | LightGBM | Gradient-boosted decision trees for regression; separate booster per endpoint |
| Machine learning | XGBoost | Regularized gradient-boosted decision trees for regression; separate booster per endpoint |
| Deep learning | LSTM | Recurrent model that processes daily input sequences, uses station identity and predicts changes from origin reading |
| Deep learning | N-BEATS | Univariate residual backcast/forecast blocks; 21-position head supervised at days 3, 7 and 21 |

Training uses absolute error objectives, seed 42, every fifth eligible training origin per station, station-balanced contributions, and CPU training. Trees allow at most 55 rounds. LSTM hidden size 24; N-BEATS 3 blocks with width 64; neural models use Adam (learning rate 0.003), batch size 512, maximum 14 epochs and patience 4. These compact settings were fixed before the run, not selected by exhaustive Grid Search. Validation uses equal station and endpoint weighting of MAE divided by a fixed training scale. See [execution records](statuses.csv) for actual selected rounds and epochs and [model notes](MODEL_NOTES.md) for documented settings.

## Evaluation metrics

The original experiment reported the following metrics. Retain its metric definitions rather than replacing them with the subsequent experiment's planned five-metric set.

| Metric | Definition / interpretation | Ideal direction |
| --- | --- | --- |
| MAE | Mean absolute prediction error in the original target units; primary accuracy measure | Lower, 0 ideal |
| RMSE | Root mean squared error, emphasizes larger errors | Lower, 0 ideal |
| NMAE (%) | 100 × MAE / absolute mean observed value | Lower, 0 ideal |
| NSE | Nash–Sutcliffe efficiency against observed mean | Higher, 1 ideal |
| KGE | Kling–Gupta efficiency: correlation, variability and mean agreement | Higher, 1 ideal |
| Bias | Mean(predicted − observed) | 0 ideal |
| Persistence skill | 1 − MAE / persistence MAE on matching observations | Higher; positive beats persistence |
| High-tail MAE | Absolute error only for high observations defined by training q95 | Lower, 0 ideal |

Station metrics are macro-averaged within country/parameter groups. Paired configuration comparisons use the common C1 training q95 threshold. Undefined metrics are missing, not zero. The normalized validation selection score is not the reported NMAE.

## Key results — C1

Families selected using validation scores; MAE below is measured on the held-out test set.

| Target | Validation-selected model | Day 3 MAE | Day 7 MAE | Day 21 MAE | Day 21 persistence skill |
| --- | --- | ---: | ---: | ---: | ---: |
| Pakistan upstream (cusecs) | N-BEATS | 9,825.752 | 13,554.423 | 19,357.996 | +17.7% |
| Pakistan downstream (cusecs) | N-BEATS | 11,195.358 | 15,555.230 | 21,543.576 | +19.8% |
| Pakistan water level (m) | N-BEATS | 0.741 | 1.337 | 3.358 | +12.4% |
| India water level (m) | XGBoost | 0.402 | 0.759 | 2.188 | +21.6% |

## Controlled configuration comparisons

All counts below are comparisons of applicable learned model/group/lead combinations, not percentages of observations or reductions in error.

| Comparison | Overall MAE improved | High-tail MAE improved |
| --- | ---: | ---: |
| C2 vs C1, matched strict monsoon origins | 39/48 | 27/48 |
| C3 vs C1, matched connected stations | 27/27 | 22/27 |
| C4 vs C1, identical origins | 14/48 | 45/48 |

- Absolute C1 MAE increased with horizon in all 16 learned family/group comparisons.
- N-BEATS won validation in three Pakistani groups, while XGBoost won for India level. Persistence remained competitive at short leads: selected N-BEATS had negative Day-3 skill in both Pakistani discharge groups.
- C3's connected Pakistani level comparison is based on Chashma alone. Its upstream context is observational, not a measured reduction factor.
- C4 improved high-tail error in 45/48 comparisons but overall error increased while tail error fell in 31/48.
- 4,744,620 saved endpoint forecasts were reported. 3,443 learned discharge forecasts were negative; original scores used unconstrained outputs.
- One seed, limited training budgets, uncertain source readings and omitted canal operations, weather and measured travel times limit generalization.

## Archive contents

- [RESULTS.md](RESULTS.md): complete supplied results narrative, including detailed paired Day-21 deltas, weak-station metrics and limitations.
- [statuses.csv](statuses.csv): original 96 execution/validation/test records, checkpoint choices, and validation scaled MAE.
- [key_metrics.csv](key_metrics.csv): C1 validation-selected test results transcribed from the supplied report.
- [MODEL_NOTES.md](MODEL_NOTES.md): documented model working and hyperparameters.
- Earlier source documentation: [reservoir dataset](../../dataset/reservoir/), [source fingerprints and quality-control reference](../../phase_1/reservoir_flow_forecasting/).

**Evidence scope:** This archive is based on the supplied December 13 RESULTS.md, statuses.csv and model notes, not the older 20-point outputs. Full local station/group metrics, predictions, trained checkpoints, execution scripts, and complete hyperparameter policy were referenced in the report but not available for this upload. Numerical RMSE, NMAE, NSE and KGE tables cannot be reconstructed from summary MAE and must be added from the original local run. No new training or fabricated scores are included.

## Next phase

Keep Phase 1 unchanged. Record future revised baselines, hyperparameter search and five-metric evaluation separately once those experiments have been completed and their results verified.
