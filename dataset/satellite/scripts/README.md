# Fetch Sentinel observations

Use [hydrovision_acquisition_images_roi.py](hydrovision_acquisition_images_roi.py) for the six-reservoir study. See [setup and full commands](../README.md) for dependencies and the exact output path. Earth Engine authorization is required.

- Use `--plan` to list candidate counts before downloading images.
- Use `--test` in a separate output directory for November 2022.
- Use `--sites Chashma` or `--sensors S1` to limit a run. Omit both options for the complete study.
- Keep the 30 m scale, 1,500 m buffer and 90% square coverage threshold for comparison with the study. The end date is exclusive.

The script groups source scenes into acquisitions, downloads tiles and writes the candidate manifest, grid definitions, quality log and accepted image sets locally. Check the [recorded log](../imagery/quality_log.csv) when comparing runs.
