# Experiment Execution

Run from the satellite experiment directory. Install dependencies with `python -m pip install -r requirements.txt`. Supply the synchronized workbook at `data/satellite_dataset.xlsx` and configure the imagery location using the validation script's command-line options (see `python scripts/01_data_validation.py --help`). The original scripts are preserved, including local path defaults; adjust these for your environment. ResNet weights may require an initial download.

Run in order:

```sh
python scripts/01_data_validation.py
python scripts/02_baselines.py
python scripts/03_indices_only.py
python scripts/03b_indices_mlp.py
python scripts/04_images_only.py
python scripts/05_combined.py
python scripts/06_evaluation.py
```

Validation creates the common sample manifest. Baselines establish reference metrics. E1 evaluates numerical indices, E2 evaluates imagery, E3 combines both and reuses cached image embeddings. Final evaluation aggregates saved metrics, predictions and learning curves. See [hyperparameters](../hyperparameters.md) for search settings.

The synchronized workbook, original tuning outputs and full results remain pending upload. Dependency versions are not pinned because the original environment freeze has not been supplied. Repository execution has not been independently tested.
