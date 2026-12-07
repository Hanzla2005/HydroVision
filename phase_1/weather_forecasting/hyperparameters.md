# Hyperparameter Configuration and Model Selection (Rainfall Forecasting)

The following settings are taken from the experiment notebook and its printed outputs, not inferred from test scores.

## What the models do

| Item | Setting |
|---|---|
| Stations | 17 river stations (Chenab 4, Indus 7, Jhelum 2, Ravi 2, Sutlej 2); each station is trained separately |
| Prediction | Rainfall exactly 7, 15 and 21 days ahead |
| Inputs | Past rain, temperature (T2M), humidity (RH2M) and time of year |
| Data | 1982 to September 2026, same dates for all stations |
| Random seed | 42 |

## Models compared

| Model | Settings |
|---|---|
| Climatology | Average rain for that time of year (reference to beat) |
| Persistence | Average rain of the last 7 days |
| Ridge | alpha = 100 (fixed), 60-day history |
| RNN, GRU, LSTM, BiLSTM, CNN, Attention, EncDec | Settings chosen by the search below |

## Search space for the deep models

| Setting | Values tried |
|---|---|
| Hidden units | 32, 64, 128 |
| Layers | 1, 2 |
| Dropout | 0, 0.1, 0.3 |
| Learning rate | 0.001, 0.002, 0.005 |
| Weight decay | 0, 0.0001, 0.001 |
| Days of history | 30, 60, 90 |

Each model gets 8 random combinations plus a default (64 units, 2 layers, dropout 0.1, learning rate 0.002, weight decay 0.0001, 60 days). Candidates are compared on validation years from 1982-2000, never on test results. Tuning was done on 2 stations (Marala and Tarbela), and the chosen settings are reused for all 17.

## Selected settings

| Model | Hidden | Layers | Dropout | Learning rate | Weight decay | History (days) |
|---|---|---|---|---|---|---|
| RNN | 128 | 1 | 0.1 | 0.002 | 0 | 30 |
| GRU | 64 | 2 | 0.0 | 0.001 | 0.0001 | 90 |
| LSTM | 128 | 1 | 0.0 | 0.001 | 0 | 60 |
| BiLSTM | 128 | 2 | 0.3 | 0.001 | 0.001 | 60 |
| CNN | 128 | 1 | 0.3 | 0.001 | 0 | 60 |
| Attention | 32 | 1 | 0.3 | 0.002 | 0.001 | 90 |
| EncDec | 64 | 2 | 0.1 | 0.005 | 0.001 | 30 |

## Training

All deep models use the AdamW optimizer, batch size 256, up to 20 epochs, and stop early after 5 epochs without improvement on validation data (best weights are kept). Rain is trained on a log scale to handle heavy storms, then converted back to mm for all results. The last 15% of training data is held out for validation.

## Test splits

Seven ways of splitting train and test data were used: A (in-month 20/10), B (months 5+1), C (first 80% vs last 20% of years), D (year blocks), E (monsoon held out), F (random, deliberately leaky) and H (walk-forward by year, test years 2022 and 2025). In every split except A and F, no test-period day is used anywhere in training.

## Notes

Hidden units and layers set model size, dropout and weight decay reduce overfitting, and the history length sets how many past days a model can see. Small models are used because rain 7-21 days ahead has little predictable signal.

The tuning gain is small (best vs default error differs by only about 0.003 to 0.025), and changing the history from 30 to 120 days barely changes results. The models mostly learn the seasonal pattern, so skill is measured against the seasonal average.

Best epoch per run is stored in `results_main.csv` and `loss_summary.csv` (not uploaded yet). All tried settings are in `hyperparameter_search.csv`.
