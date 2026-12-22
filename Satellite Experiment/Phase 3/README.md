# HydroVision Phase 3
Download the [report](HydroVision-Phase3.html) and [workbook](HydroVision-Phase3.xlsx). See [spatial scores](sensor_macro.csv) and [bounded sensitivity](guarded_scores.csv). Read DESIGN.md before FOLLOWUP.md. Delay means local level age in days. Flow 0 excludes local discharge, 1 includes it where recorded. H, W and S mean history, weather and satellite. Forecast MAEs are metres. Fold 2023 spans 2023–25. Newer in updates is a count, in stress it is a fraction. Fractions in CSV files are on a 0–1 scale for probabilities. Skill can be negative.

## Reproduction
This package records code and summaries. Raw archives, trained parameters, cached features, and full audit/split tables remain in the lab workspace. It is not a standalone training dataset. Use an isolated workspace copy to avoid replacing derived files. From the Phase 3 directory run Python with -B on each script in order.
1. prepare.py then tune.py in the lab torch environment with cached ResNet weights. Run compare.py then robust.py.
2. delays.py 0 then delays.py 1, earlier.py, ablations.py and score.py. See verification.json for matching checks.
3. update.py then stress.py and update_ci.py. The stress run checks agreement against updates.csv.
4. publish_phase3.py builds the report, workbook and zip. Numerical narrative is a snapshot of this run. Reconcile text before reusing it for different inputs. SHA256.txt covers packaged source and results.
