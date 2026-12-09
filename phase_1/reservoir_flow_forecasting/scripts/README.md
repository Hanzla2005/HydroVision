# Reproduction scripts

The archived scripts are the versions provided for the executed local experiment; the ML fixed version handles the absent Pakistani level target in G. No GitHub execution or version-pinned environment has been verified. Local Python 3.13.5, CPU PyTorch.

From this experiment folder, create a virtual environment, install requirements (CPU PyTorch if appropriate), and put the exact original files in data/raw/:
- India_CWC_3_Reservoirs.xlsx
- Pakistan_FFC_17_Points.xlsx

Check [source hashes](../results/source_hashes.csv); renaming another version is not sufficient if its bytes differ.

Run in order:
```powershell
python scripts/01_data_audit.py
python scripts/02_preprocessing.py
python scripts/03_finalize_and_split.py
python scripts/04_configuration_engine.py
python scripts/05_features_and_baselines.py
python scripts/06_machine_learning_fixed.py
python scripts/07_deep_learning.py
```

Stages 06–07 support --configs C for the primary run and resume completed compatible outputs. Data, manifests, model weights, predictions and audit reports are generated locally. Preserve original raw workbooks and output directories. The experiment snapshot does not contain local trained weights or per-origin predictions.

08_lookback_ablation.py is archived for provenance only; its actual execution stopped at a station-coverage assertion. Do not treat it as a successfully completed pipeline stage.
