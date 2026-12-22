# HydroVision | Phase 4 | When does newer imagery improve forecasts?
[Phase 3 study and reading trail](../Phase%203/HydroVision-Phase3.html) | [Frozen extension](PLAN.md)

Phase 3 suggested that an image taken after a delayed gauge reading could restore information about current reservoir storage conditions. We reproduced the seven-day updated predictions within numerical tolerance, extended the same recipe to three and 21 days, then tested whether image content beats a control that knows acquisition timing and quality.

## Design
Chashma, Mangla and Tarbela. Use Phase 3 cached forward-calibrated satellite estimates and historical forecasts. At issue time the newest accessible level is d days old. Predict level h days ahead. Flow 0 withholds discharge and flow 1 admits recorded local discharge. Both keep level history. Only a newer available image can update the baseline. Extrapolate level by historical median seasonal change, then blend using validation weights in quarter steps. The timing control independently blends the Phase 3 quality forecast on the same eligible dates. Learners differ between branches, so the contrast cannot isolate every source of skill.

Training through September 2020, validation January 2021 through September 2022, historical evaluation 2023-25. Compare identical dates across delays within reservoir and horizon. Mean absolute errors in metres are averaged equally over sites. Positive skill means a reduction against the gauge baseline. Interval sheet uses the named comparator. Approximate 95% simultaneous bands use 2,000 synchronized circular 60-day block draws over six delays and both controls per flow and horizon. No adjustment across horizons or prior research decisions.

## MAE reduction against gauge baseline (%)
| Level age | No flow +3 | +7 | +21 | Flow +3 | +7 | +21 |
|---|---|---|---|---|---|---|
| 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| 1 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| 3 | 0.29 | 0.06 | 0.00 | 0.18 | 0.07 | 0.00 |
| 7 | -0.93 | -1.92 | 9.50 | 0.78 | 0.31 | 0.05 |
| 14 | 7.89 | 7.10 | 13.47 | 0.43 | 1.15 | 0.10 |
| 21 | 25.42 | 25.27 | 16.92 | 10.54 | 7.82 | 0.05 |

## What survives the controls?
At 21 days of delay without discharge, three-day and seven-day skill against timing was 26.8% and 23.7%, with simultaneous lower limits of 15.4% and 12.5%. At 21 days ahead the timing branch scored 3.351 m and the update 3.401 m. Thus the 16.9% gain against gauge alone cannot establish added image value at that lead. With discharge, every longest-delay simultaneous band includes zero.

We anchored a last reading every 28 days from 1 January 2023 and retained only site episodes with all six ages observed. At age 21 without flow, gains were 19.2%, 19.3% and 17.2% across leads (104, 104 and 102 episodes). This simulates consecutive level loss at six checkpoints. The availability of discharge stays fixed by scenario. The archive cannot show whether outages themselves coincide with severe events.

Upper and lower deciles use site-specific training levels. At age 21 with flow, upper-decile error increased 23.3% and 12.5% at three and seven days. Without flow it decreased 13.2% and 11.9%. Lower-tail results cover only 91 site-days from two reservoirs per lead. These are descriptive level errors, with no direct evidence on flood thresholds or downstream discharge.

## Decision
Prioritize the short leads during prolonged level delays without discharge. Preserve the adverse high-level result and compare against an unchanged gauge fallback before operational recommendations. Freeze the rule and collect matched observations after December 2025 for independent validation. Both local source archives end there. This study reuses historical dates and is exploratory.

Reproduce with python -B run.py from the existing workspace. Keep the Phase 3 inputs and audit files. The workbook contains the aggregate and station CSV tables. Skill fields are fractions. The package omits raw data and cached model outputs.
