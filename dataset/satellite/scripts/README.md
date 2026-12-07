# Dataset extraction and validation
From dataset/satellite, install dependencies: `python -m pip install -r requirements.txt`. Set your authorized Earth Engine project (`$env:EE_PROJECT = "your-project-id"` in PowerShell; `export EE_PROJECT=your-project-id` in Bash).

```sh
python scripts/extract_satellite_imagery.py --output satellite_imagery --size 256 --workers 6
python scripts/extract_satellite_indices.py --images-root satellite_imagery --output satellite_indices --workers 6
python scripts/validate_satellite_dataset.py --dataset ground_truth/reservoir_satellite_dataset.xlsx --images satellite_imagery --output validation
```
Both extraction scripts accept --test (November 2022); use separate output directories for tests. Indices require the imagery grid.json files. Imagery uses direct NPY downloads, not batch exports. Index checkpoints and accepted image metadata support resumption; quality_log.csv appends on reruns, so deduplicate by site/sensor/month before counting. The optional --cancel-all flag cancels READY/RUNNING Earth Engine tasks; do not use it for routine extraction. Extraction outputs retain original filenames for compatibility with the workbook. The workbook is a frozen snapshot; rerunning extraction may change coverage as source archives evolve.