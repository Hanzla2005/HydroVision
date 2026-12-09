# Weather Forecasting

Predict daily rainfall 7, 15 and 21 days ahead using previous rainfall, temperature, humidity and time of year.

## Site coverage

| Item | Coverage |
|---|---|
| Project weather dataset | 20 sites: 17 Pakistan + 3 India |
| Completed notebook run | 17 Pakistani sites |
| Common period in this run | 1 January 1982 to 19 September 2026 |
| Saved output | 4,080 metric rows |

The [executed notebook](scripts/Rainfall_Forecast_All_Stations.ipynb) loads only the five Pakistani river workbooks: Chenab, Indus, Jhelum, Ravi and Sutlej. Its saved completion output explicitly reports 17 stations.

The three Indian sites, **Gobind Sagar-Bhakra, Pong and Thein-Ranjit Sagar**, have weather files in the [source dataset](../../dataset/weather/), but this run does not include them. The existing results therefore describe the 17 Pakistani sites. A complete 20-site run remains to be done.

## Models

- Baselines: climatology, persistence and Ridge regression.
- Neural models: RNN, GRU, LSTM, BiLSTM, CNN, Attention and Encoder-decoder.

## Experiment details

The notebook contains the split definitions, model training and saved results. Configuration C is the chronological comparison; H tests later years using earlier training data. The other configurations are documented in the notebook and should be interpreted according to their split design.

See [hyperparameters and training settings](hyperparameters.md) for the full model configuration and [the notebook](scripts/Rainfall_Forecast_All_Stations.ipynb) for the executed outputs.
