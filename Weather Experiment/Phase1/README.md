## Rainfall forecasting: all rivers (Pakistan, India side, Nowshera)

Completed: 15 December 2026

21 stations, 21 target series (daily rain in mm), four configurations, five models and Day 3/7/21 forecast horizons.

Stations by river: Chenab 4, Indus 7, Jhelum 2, Ravi 2, Sutlej 2, India-side dams 3 (Gobind, Pong, Thein), Kabul 1 (Nowshera).

| Configuration | Design |
|---|---|
| C1 | All-month chronological split: oldest 70% of days train, next 15% validate, newest 15% test |
| C2 | June to September only, same chronological split |
| C3 | Upstream-aware: adds upstream rain and temperature as inputs (17 stations; skipped for Nowshera and the 3 India-side dams, which have no upstream file) |
| C4 | Flood-year test: 2020 and 2025 held out for testing, all other years used for training and validation |

## Models

1. Baselines: Same as today, Seasonal average. 
2. Deep learning: LSTM, Attention, GRU.

## Metrices
Five metrics: RMSE, MAE, NSE, Correlation, Bias %.

## Training Setup
Training setup (the same for all three deep learning models, following the paper's GRU method): last 7 days as input, 64 recurrent units, dropout 0.3, a 32-unit dense layer, Adam at 0.001, batch size 256, up to 30 epochs with early stopping (patience 3), single seed (42). Inputs are temperature, humidity, rain and two time-of-year signals (plus upstream rain and temperature in C3). Scaling is learned from training days only. The target is the rain amount in mm, not rain/no-rain.

## Results

240 station/configuration/horizon cases, 1,200 model records. The best of the three deep learning models beat both baselines in 213 of 240 cases (78 of 80 at Day 3, 75 of 80 at Day 7, 60 of 80 at Day 21). Lowest RMSE across all five models: Attention 85, GRU 74, LSTM 54, Seasonal average 27, Same as today 0. The three deep learning models differ by only about 0.1% in RMSE, so no single one can be called better. All three are far better than Same as today (about 36% to 41% worse than the Seasonal average) and only slightly better than the Seasonal average. On MAE the deep learning models are 0.7% to 3.5% worse than the Seasonal average. These are descriptive test comparisons from one training run.

Average RMSE, % better than the Seasonal average (higher is better):

| Horizon | LSTM | Attention | GRU |
|---|---|---|---|
| Day 3 | 1.40% | 1.40% | 1.50% |
| Day 7 | 0.97% | 1.01% | 0.98% |
| Day 21 | 0.20% | 0.28% | 0.16% |

By river (best of the three deep learning models, average over configurations and horizons):

| River | % better than Seasonal average |
|---|---|
| India-side dams | 2.59% |
| Jhelum | 1.74% |
| Chenab | 1.12% |
| Indus | 0.83% |
| Ravi | 0.61% |
| Sutlej | 0.41% |
| Kabul (Nowshera) | -0.25% |

## Other findings:
- Best stations: Pong Dam (3.03%), Thein (2.38%), Gobind (2.37%). Nowshera (-0.25%) and Sukkur (0.00%) are the only stations where the deep learning models do no better than the Seasonal average.
- At Day 21, C2 (Monsoon) and C3 (Upstream) keep a small gain (about +0.4% to +0.6%). C1 and C4 show no gain. On the same 17 stations, the GRU moves from -0.14% in C1 to +0.43% in C3 at Day 21; at Day 3 and Day 7 upstream data makes no difference.
- Skill is very low. Average NSE: LSTM 0.031, Attention 0.032, GRU 0.031, Seasonal average 0.015, Same as today -0.842. Average correlation: 0.208, 0.216, 0.211, 0.203, 0.092. At Day 21 correlation is no better than the Seasonal average.
- All models under-predict rain. Average bias: LSTM -46.8%, Attention -46.7%, GRU -46.5%, Seasonal average -54.8%, Same as today +0.5%. The test years are much wetter than the training years: average rain over the 21 stations was about 0.8 to 1.0 mm/day in the 1990s and about 2.4 to 2.6 mm/day since 2020.


## Limitations: 
single seed and fixed settings (no hyperparameter search); one test period per configuration; the test years are much wetter than the training years, so all models under-predict; gains over the Seasonal average are small and the models are worse on MAE; C4 trains on years both before and after the 2020 test year, so it tests flood years but is not a strict forecast of the future; C3 covers 17 of 21 stations, and the two stations of Jhelum, Ravi and Sutlej share identical upstream numbers; rows with no data (-999) were removed. Raw data and trained models are not included.
