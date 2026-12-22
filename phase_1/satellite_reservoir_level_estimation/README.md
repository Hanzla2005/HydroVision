# Satellite-Based Reservoir Level Estimation

## Objective
Estimate observed monthly reservoir water levels (metres) using Sentinel-1 radar imagery, Sentinel-2 optical imagery and six numerical satellite features. This is contemporaneous estimation, not future flood forecasting.

## Dataset and experimental protocol
See the [archived monthly satellite dataset](https://github.com/Hanzla2005/HydroVision/tree/c94579309deaf79bfbe63b3d6c4716c955dc62e8/dataset/satellite/) and [reservoir dataset](../../dataset/reservoir/). Monthly composites are matched to month-end reservoir levels, a temporal approximation. The reported common dataset contains 484 samples across six reservoirs, with chronological per-reservoir splits of 335 training, 70 validation and 79 test samples. All input configurations use the same samples. Preprocessing and PCA are fitted on training data only; hyperparameters and model families are selected using validation MAE. These protocol details are reported from the experiment workflow; prediction files still require repository upload and the workflow requires independent audit.

## Baselines
- **Training mean:** predicts the mean training reservoir level, a minimal reference.
- **Monthly climatology:** predicts the training mean for the corresponding calendar month, with overall training mean as fallback. Primary reference because reservoir levels are seasonal.
- **Linear regression:** ordinary linear mapping from the six satellite indices to reservoir level, a simple satellite-based benchmark.
Persistence is not the primary baseline because historical observed levels are not inputs to this contemporaneous estimation task.

## Input configurations and models
- E1: six indices (VV, VH, SAR water area, NDWI, MNDWI, optical water area); Ridge, Random Forest, XGBoost and MLP.
- E2: paired 256 x 256 radar and optical visualizations; frozen ResNet-18 embeddings (512 per sensor), reduced to 16 PCA components, followed by Ridge, Random Forest, XGBoost or MLP. A lightweight dual-branch CNN is also evaluated.
- E3: 16 image components plus six indices, using the same regression families; a multimodal fusion CNN is also evaluated. Custom CNN inputs are resized to 64 x 64 for CPU training.

## Evaluation
MAE and RMSE are in metres; R² measures explained variation relative to the observed mean; NRMSE is RMSE divided by the observed range times 100; bias is mean prediction minus observation; skill is 1 minus model MAE divided by climatology MAE. Undefined metrics are not interpreted as zero. Reported macro metrics average reservoir-level scores equally, so macro skill is not necessarily the ratio of macro MAEs.

### Fixed model family selected by macro validation MAE
Reported test results from the completed local runs:

| Configuration | Model | MAE (m) | RMSE (m) | R² | NRMSE (%) | Bias (m) | Skill |
|---|---|---:|---:|---:|---:|---:|---:|
| Baseline | Mean | 8.655 | 10.020 | -0.248 | 36.130 | -2.921 | -1.089 |
| Baseline | Climatology | 4.080 | 5.252 | 0.523 | 21.130 | -2.232 | 0.000 |
| Baseline | Linear regression | 4.791 | 5.715 | 0.436 | 23.645 | -2.001 | -0.296 |
| E1 | MLP | 4.421 | 5.532 | 0.442 | 23.422 | -1.940 | -0.252 |
| E2 | ResNet-18 + Ridge | 2.743 | 3.331 | 0.725 | 15.327 | -0.525 | 0.198 |
| E3 | ResNet-18 + Ridge | 2.626 | 3.189 | 0.749 | 14.667 | -0.690 | 0.253 |

E3 Ridge is the overall validation winner (validation MAE 2.290 m). Its test macro MAE is 35.64% lower than climatology and 4.27% lower than E2 Ridge. E1 Random Forest has a lower observed test MAE (3.437 m) than E1 MLP, but is not the fixed validation-selected model. Reservoir-specific validation selections yield test macro MAEs of 4.353, 3.862 and 2.718 m for E1, E2 and E3 respectively.

## Limitations and proposed follow-up
The 79 test samples are limited; statistical significance of the E3 improvement has not been established. Monthly compositing and month-end labels are not simultaneous observations. Fixed reservoir boundaries, cloud screening and reduced spatial detail may affect performance. A resolution ablation (128, 256 and 512 pixels), water-mask quality audit, and rolling-origin validation are potential follow-up studies. These have not yet been performed. Preserve the existing test results and use training/validation data for further development.

## Reproducibility status
This README records the reported local experiment results. The original experiment scripts are available in [scripts](scripts/README.md), with [hyperparameter settings](hyperparameters.md) and [dependencies](requirements.txt). Synchronized labels, exact selected hyperparameter logs, prediction files and evaluation figures remain pending upload; the results have not been independently reproduced from this repository.
