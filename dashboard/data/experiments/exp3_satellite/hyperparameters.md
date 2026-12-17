# Hyperparameter Configuration and Model Selection

The following settings are taken from the recovered experiment scripts, not inferred from test scores.

| Model | Search space / fixed settings |
|---|---|
| Ridge | alpha: 0.01, 0.1, 1, 10, 100 |
| Random Forest | 300 trees; max depth: 3, 6, unrestricted; minimum leaf samples: 2, 4 |
| XGBoost | max depth: 2, 3; trees: 100, 250; learning rate: 0.05; subsample: 0.9; column subsample: 0.9 |
| MLP (E1) | 32 and 16 hidden units; ReLU; dropout 0.15 after both hidden layers; maximum 500 epochs; patience 40 |
| MLP (E2/E3) | 32 and 16 hidden units; ReLU; dropout 0.15 after first hidden layer; maximum 300 epochs; patience 30 |
| DualCNN / FusionCNN | Separate image branches; 32-unit regression head; dropout 0.2; maximum 150 epochs; patience 30 |

Neural networks use Adam (learning rate 0.001, weight decay 0.001), scaled-target MSE training loss and validation MAE in metres for early stopping. Random seed 42 is used in model training. Image embeddings use frozen ResNet-18 and training-fitted PCA (up to 16 components). Ridge regularization controls coefficient magnitude; tree depth and leaf size constrain overfitting; boosting learning rate controls incremental updates. The compact neural architectures reflect the limited training sample count.

Each reservoir is trained separately. Grid candidates are compared using validation MAE, not test MAE. Exact winning tree and Ridge settings per reservoir must be obtained from the local tuning.csv outputs; those outputs have not yet been uploaded. The scripts contain the full search grids.

Reported E1 MLP best epochs: Tarbela 316, Mangla 490, Chashma 42, Gobind Sagar 431, Pong 83, Ranjit Sagar 47.
