# HydroVision | When do satellite observations improve forecasts?

Research record 03 · 20 December 2026 · First retrospective model cycle

[Evidence workbook](HydroVision-results.xlsx) · [P0 protocol](../00_protocol/P0.md) · [Verification](study_verification.json)

## 1. What to tell the supervisor

We began by testing whether upstream reservoir images improve future river discharge predictions across the border. We trained hydrology, weather and satellite models, matched their forecast dates and simulated the loss of Indian upstream measurements. **Our primary comparison did not support a downstream forecasting benefit.** At seven days, the satellite model increased the combined scaled error at Balloki and Sulemanki by 2.45%.

We then asked a separate question. If a reservoir gauge stops reporting, can imagery help predict the reservoir's own future level? In a retrospective simulation across Tarbela, Mangla and Chashma, imagery reduced seven-day level error by 10.31% when the latest level was 30 days old and local flow telemetry was also withheld. With current levels the satellite model was 0.89% worse. With 30-day-old levels but current local discharge available, its improvement fell to about 0.5%.

The strongest interpretation is conditional. Imagery can help reconstruct the state of a reservoir during prolonged information gaps. That state is only part of what controls downstream discharge. Operations, diversions and intervening rainfall can weaken the connection. We did not establish that imagery predicts reservoir releases or operational flood warnings.

**Publication position.** Preserve the negative cross-border result. Present the reservoir experiment as an exploratory extension chosen after the primary result was known. It needs independent replication. This report distinguishes the two so the more encouraging finding cannot retrospectively replace the original hypothesis.

## 2. Experimental sequence and decision log

|Step|What we did|Why it matters|
|---|---|---|
|P0|Verified 41 target series, 8,958 candidate observations and 4,276 stored satellite sets. Recovered 484 original monthly labels and screened 3,092 acquisition records.|Established provenance, clocks, common dates and missingness.|
|P1|Ran all 41 series at 3, 7 and 21 days, with 123 main comparisons, plus rolling eastern replays.|Established practical references and measured the cost of model selection.|
|P2|Added delayed point weather and upstream point summaries for the eastern corridors.|Tested weather against future flow or level, without relying on a weak standalone rainfall model.|
|P3|Computed native-grid visible water area and frozen ResNet-18 embeddings at 224 and 448 pixels. Fit independent radar and optical level estimators.|Tested whether images capture reservoir state.|
|P4|Compared no images, timing and coverage only, water area, earlier-trained level proxies and image-derived estimates. Scored matched outages, missing-sensor and earlier-period controls.|Separated image content from observation timing and controlled for gauge availability.|
|P5|Screened direct versus change targets, two tree sizes and three iteration counts, tested extreme weighting, intervals and five GRU seeds.|Tested complexity with fixed validation rules. No graph neural network was justified by the primary result.|
|P6|Saved row-level forecasts, compared paired errors, checked labels and ran circular block resampling.|Estimated uncertainty and recorded failures. This remains retrospective.|
|Follow-up|Withheld recent Pakistani levels and tested whether the same principle helps closer to the observed reservoir. Checked older years, sensor delay, placebo dates and current flow availability.|Identified a narrower and potentially useful research direction.|

The dashboard was excluded. Prior experiment directories and source datasets were preserved. The [before-scoring design note](DESIGN.md) and [later outage note](OUTAGES.md) mark the sequence. The timestamps are a local research record, not an external preregistration.

## 3. Hydrological benchmark

Pakistan's main models train through 2020, validate in 2021–22 and evaluate 2023–25. Indian level models train through 2019, validate 2020–21 and evaluate 2022. No final refit. Forecasts use an observed morning origin in Pakistan, t−1 in India, at least 21 observed days in the recent 30 and a real lead-specific target in the partition. The newest Indian inputs are delayed by assumption. Some historical years had already been inspected in earlier experiments. The changed dates, data checks, target eligibility and model definitions prevent a direct leaderboard comparison to Phase 2.

H is the lowest validation MAE hydrology candidate for each series and lead. HW chooses among weather-enhanced trees. Seasonal is the exact training month-day median with the training median as fallback. MAEs below are means of per-station errors, in cusecs for discharge and metres for levels.

|Group|Lead|Seasonal|Persistence|H|HW|
|---|---:|---:|---:|---:|---:|
|Pakistan U/S|3|15,232|9,802|8,956|8,949|
|Pakistan U/S|7|15,293|15,106|12,600|12,576|
|Pakistan U/S|21|15,493|25,668|15,289|15,690|
|Pakistan D/S|3|17,834|10,936|10,213|10,369|
|Pakistan D/S|7|18,186|17,280|15,074|14,484|
|Pakistan D/S|21|18,671|29,754|19,158|19,429|
|Pakistan levels|3|4.85|0.76|0.40|0.40|
|Pakistan levels|7|4.83|1.58|0.86|0.86|
|Pakistan levels|21|4.75|3.99|1.94|1.97|
|Indian levels|3|3.01|1.12|0.48|0.45|
|Indian levels|7|2.95|2.00|0.68|0.72|
|Indian levels|21|3.19|4.26|2.01|1.74|

Across the main 123 validation selections, local 30-day LightGBM direct and change models won 38 and 28, pooled LightGBM won 22, XGBoost 12, GRU ensemble nine and the other controls 14. The GRU was eligible only for the four eastern U/S targets and hence won nine of its twelve main cells. It used five seeds rather than choosing the best test seed. Static candidates can outperform the validation winner on later observations. Validation performance does not guarantee stable future rankings.

HW beat H on 58 of 123 test cells. In a tighter comparison, adding delayed local weather improved 63 of 123 direct trees and 63 of 123 change trees. These counts overlap and do not measure effect magnitude. Point observations are a weak approximation of storm forcing over entire upstream catchments. No archived issue-time numerical weather predictions or catchment polygons were used.

**Model details.** Inputs include seasonal sine/cosine, recent levels or flows, differences, rolling mean, spread, range and valid count. Missing lags remain missing for trees. Ridge uses training medians and training normalization. Change models add the current permitted reading back to the predicted change. Nonnegative clipping applies to flow outputs. The standard trees use 75 boosting iterations at 0.065, LightGBM L1 loss with 15 leaves or XGBoost absolute error with depth four. Pooled change models use site median/IQR, site indicators and 120 iterations, with daily or every fifth training sample. The eastern U/S study compares 14, 30 and 90 days and fifth-origin sampling. See [per-model results](hydro_scores.csv) and [per-station skill and bias](scores/benchmarks.csv).

The GRU uses 30 daily steps, normalized asinh history, availability mask, season, station embedding, 32 hidden units and three masked change heads. It trains with Adam 0.003, batch 512, early stopping patience five, at most 28 epochs and seeds 11, 23, 42, 67, 101. Five checkpoints, histories and predictions are saved in neural/. Pooling covers Balloki, Sulemanki, Sidhnai and Islam U/S only. CUDA was verified on the P5000. Other models use CPU. The 12-setting eastern sensitivity grid used direct or change targets, 7 or 23 leaves and 35, 80 or 150 iterations for each of history, hydrometeorology, quality flags and area.

## 4. Acquisition-level reservoir estimation

The original 2.626 m result estimated monthly level with paired images. The following study uses one best-covered pass per sensor, reservoir and date. Both scores and evaluation dates differ from the original. We did not retrain the old monthly experiment.

|Method|S1 validation MAE m|S1 test MAE m|S2 validation MAE m|S2 test MAE m|
|---|---:|---:|---:|---:|
|Monthly seasonal median|6.873|4.865|7.282|5.125|
|Monotone area curve|2.854|3.127|3.009|3.020|
|Frozen image 224 + Ridge|2.292|2.308|3.198|4.671|
|Frozen image 448 + Ridge|2.067|2.105|2.452|3.954|
|Image + area/quality 224|1.741|2.462|1.857|2.838|
|Image + area/quality 448|1.641|2.256|1.627|2.334|

There were 173 radar and 200 optical validation records, 344 radar and 507 optical evaluation records. Each reservoir receives equal weight. The Indian split trains through 2019, validates 2020 and tests 2021–22. Pakistan trains through 2021, validates 2022 and tests 2023–25. The seasonal control uses the training monthly median, with overall median fallback. Water area counts blue mask pixels × 0.0009 km². Isotonic regression fits the training area–level relationship. The images are rendered visualizations. Larger input size retains more spatial detail without restoring missing physical bands.

We used cached ImageNet ResNet-18 weights and normalized 512-dimensional features. Scale and fit up to 12 PCA components on training records per sensor/site. For the combined branch append visible area, valid square and ROI fractions, then standardize and choose Ridge alpha 1, 10 or 100 by validation MAE. The 448 combined branch won average validation for both sensors. Radar image-only at 448 had lower test error, which we report without changing the validation choice. Site variation is substantial. The combined 448 optical score at Bhakra was 5.28 m versus seasonal 4.63 m.

**Correction recorded.** An early draft comparison misaligned the sorted labels with the embeddings. We reset the index, matched by acquisition ID, checked every match and reran the estimation before scoring downstream fusion. The earlier image scores are invalid. Downstream image-level estimation separately maps by ID and uses fixed Ridge alpha 10, with training restricted to prior calendar years and the fold training cutoff. No later test labels were fed to the flow model. See [sensor-level scores](satellite/level_scores.csv).

## 5. Primary hypothesis and results

The original question asked whether satellite-derived Indian reservoir state improves downstream U/S discharge when Indian gauges disappear. The sites were Balloki downstream of Ranjit Sagar on the Ravi, and Sulemanki downstream of the Bhakra and Pong corridors on the Sutlej. We assess t+7 at the local station. U/S denotes the arriving side of that Pakistani structure.

|Site|Forecast dates|Hydrology H|Selected no-image|Timing and quality|Selected satellite|Satellite choice|
|---|---:|---:|---:|---:|---:|---|
|Balloki|1,087|4,889|4,727|4,878|5,091|Area|
|Sulemanki|1,043|5,897|6,881|6,861|6,955|Image-derived level|

These are MAEs in cusecs. The no-image reference could choose hydrology, local or upstream weather and local/connected discharge context. Balloki selected a history-only change model. Sulemanki selected a direct hydrometeorological tree. The latter lost to H in the evaluation block despite winning validation. This is a warning about distribution shift. A broad model search is not a substitute for stable out-of-time skill.

For each site divide MAE by training target IQR and average the two scaled results equally. Skill is one minus the candidate-to-reference loss ratio. Positive is better. The no-image loss was 0.6782 and the satellite loss 0.6948. Skill was **−2.45%** with a conditional paired 95% interval of **−4.04% to −0.43%**. Compared with timing and coverage only, satellite skill was −2.01% with interval −4.83% to +1.42%. The 5% positive gate failed. The confidence intervals use 2,000 synchronized circular block draws with 60-day blocks. The 30- and 90-day results have the same direction. They condition on these trained models and only three evaluation years. They do not capture all model-selection or climate uncertainty.

On the matched fresh-weather and satellite dates the primary skill was −2.47%. The image model did not lose simply because some dates lacked imagery. The seven-day 2017–22 annual replays also show a larger average scaled error for the selected satellite branch at both primary stations. Detailed [paired scores](scores/fusion_scores.csv), [model choices](scores/selection.csv), [daily predictions](scores/seven_day_forecasts.csv) and [intervals](scores/bootstrap.csv) are retained.

**Fairness check.** A practical model comparison mixes the value of features with the cost of selecting among models. Holding the direct LightGBM specification fixed, adding area to the quality control changed MAE from 5,049 to 5,110 at Balloki and from 7,086 to 7,148 at Sulemanki. Holding change prediction fixed, it changed 4,759 to 4,757 and 5,231 to 5,279. The individual branches tell a more cautious story than a sweeping claim that imagery makes every forecast worse.

On the overlap with measured Indian levels, we compared four direct models on the same dates, with/without Indian measurements and with/without water area. In the full simulated outage, the missing-gauge area comparison changed from 4,036 to 4,068 cusecs at Balloki and from 2,537 to 2,491 at Sulemanki. The average yearly gain from area was not larger under measurement loss at either site. The 7/30/90-day windows are paired slices of precomputed measured and permanently masked models. They test fallback behavior, not how a stateful model recovers on the first day after an outage. See [blocked results](scores/blocked.csv).

### High flows and uncertainty

Training q95 is a statistical high-flow threshold for U/S discharge. At Sulemanki, weighting reduced high-tail error from 51,096 to 44,322 cusecs against the same unweighted area-direct model, while ordinary error rose from 1,871 to 2,152. At Balloki the corresponding tail error improved from 33,368 to 28,500 and ordinary error rose from 3,236 to 3,618. Both fail the proposed ordinary-day safeguard. The separate hydrometeorological quantile model produced nominal 80% intervals with 77.6% and 69.3% overall coverage at Balloki and Sulemanki. On high outcomes those intervals covered only 24.6% and 23.4%. Conditional tail coverage is a diagnostic, not a requirement that every subset have 80% coverage. These bands are unsuitable as a safety guarantee. We did not fit official flood alarm probabilities from the few independent D/S events.

## 6. Exploratory question | What happens when a local gauge goes stale?

After the primary experiment, we froze a separate design to predict future levels at three Pakistani reservoirs. We shift the newest available level back by 0, 7, 30 or 90 days, with no local U/S or D/S telemetry in the core comparison. This models persistent delay on every issue date. It is different from a documented outage with a known repair date. Compare exactly the same origins for all four delays. Training uses labels through 30 September 2020, validation uses 2021 through 30 September 2022, and evaluation covers eligible 2023–25 issues. The additional boundary gaps guard against leaking delayed gauge labels through calibration. The image-level model also leaves at least 91 days between its training cutoff and forecast-year start.

The no-image model selects last level, training seasonal median, anomaly persistence, direct or change trees with delayed level history and optionally weather. Quality adds satellite age and ROI coverage. Content adds visible area, area changes and optionally forward-trained image level. Model selection uses validation MAE. If no pass is fresh the prediction reverts to the no-image reference. There are 1,021 Chashma, 1,009 Mangla and 1,016 Tarbela seven-day decisions per delay. They share events and imagery.

|Newest level age|No image MAE m|Quality only m|With content m|Skill vs no image|95% paired interval|
|---|---:|---:|---:|---:|---|
|Current|0.865|0.855|0.872|−0.89%|−3.03 to +1.16%|
|7 days|1.469|1.459|1.443|+1.73%|−1.99 to +6.10%|
|30 days|3.036|3.051|2.723|+10.31%|+4.95 to +16.37%|
|90 days|3.825|3.746|2.807|+26.62%|+17.14 to +35.92%|

These are ratios of equally averaged station MAEs in metres. Unlike the primary discharge statistic, there is no IQR normalization here. At 30 days the mean of the three site-specific percentage gains is about 8.2%. Absolute gains are larger at the two reservoirs whose levels vary more.

|30-day delay, t+7|No image m|With content m|Reduction|Validation-selected branch|
|---|---:|---:|---:|---|
|Chashma|0.625|0.603|3.5%|Direct area|
|Mangla|4.464|3.808|14.7%|Area with change target|
|Tarbela|4.018|3.757|6.5%|Area plus image estimate|

This supports the value of observed surface state under specified information loss. Two sites selected an area-based method. It does not establish a general advantage for deep image embeddings.

### Stress tests and limitations of the gain

- **Year by year.** At 30 days of latency, mean seven-day MAE was 2.90 → 2.58 in 2023, 2.71 → 2.51 in 2024 and 3.62 → 3.18 in 2025. Coverage was lower in 2025. Common-date selection can exclude periods with poor gauge quality.
- **Earlier replay.** Earlier 2020, 2021 and 2022 annual folds showed 3.041 → 2.988, 3.456 → 3.180 and 3.316 → 3.154 m at 30-day latency. Gains are smaller than the later block. In 2020 the coverage-only control scored 2.956, slightly better than content. These years were already used in other analyses.
- **Available inflow and outflow.** Adding current local U/S and D/S information where recorded reduced the no-image error at 30 days to 2.021 m. Content achieved 2.011 m and quality alone 1.989 m. At 90 days the corresponding reference and content scores were 3.587 and 2.922 m. Availability of other telemetry changes the conclusion.
- **Same model and slower satellite processing.** Fixed direct trees at 30 days had 3.036 m no-image MAE. With area, the errors were 2.856, 2.922 and 2.962 m for 1, 3 and 7 processing days plus an hour. A 365-day shifted area placebo with one processing day scored 3.027 m. At 90 days the direct comparison was 3.499 → 2.802 m. The selected 26.62% gain is sensitive to reference choice.
- **Other horizons.** At 30 days, the three-day result was 2.894 → 2.608 m. At 21 days, the no-image selector chose a poor seasonal reference at Tarbela. Compare both content and quality before interpreting the large apparent gain. Pooled 21-day errors were 4.939 reference, 3.530 quality and 3.360 m content. Never attribute all of this difference to image content.

[Per-reservoir scores](scores/reservoir_scores.csv) · [Intervals](scores/level_intervals.csv) · [Year checks](scores/level_years.csv) · [Earlier years and current discharge](scores/replication.csv) · [Delay and placebo checks](scores/sensitivity.csv)

## 7. Paper framing, limitations and next scientific milestone

**Proposed title** · When do irregular satellite observations help hydrological forecasting? Evidence from delayed reservoir gauges and transboundary flows in the Indus Basin

A defensible manuscript should lead with the information available at the forecast date, report the original hypothesis and its failure, then explain the separate exploratory local-state study. A recommended figure sequence is the monitored river network, observation availability, as-of processing, paired downstream skill, error by local level delay, and robustness to remaining telemetry. Cite [Hirpa et al. on South Asian upstream remote sensing](https://doi.org/10.1016/j.rse.2012.11.013), [Nearing et al. on missing streamflow](https://doi.org/10.5194/hess-26-5493-2022), [Peña-Luque et al. on radar/optical water detection](https://doi.org/10.3390/rs13163279) and [Dossou Codjia et al. on reservoir area–level estimation](https://doi.org/10.1016/j.jag.2025.104523). The comparison matrix in the original report details their scope.

1. The reviewed historical years are not blind. A future confirmation needs time-stamped, previously unseen Pakistan readings and a frozen model and availability policy. The audited hydrological files end in 2025.
2. Assumed reporting delays, POWER weather and acquisition availability are simulations. Test station-specific publication logs, genuine multi-week outages and recovery, gauge reliability and satellite latency. Missingness may be related to extremes.
3. The Indian Phase 2 workbook discrepancy remains. No complete release series, catchment precipitation fields or archived issued NWP were available in the verified inputs. Daily flow targets cannot determine inundation or deliberate operations. These are higher-value data needs than an unmotivated larger model.
4. Six reservoirs, three local delay sites and a small number of storms limit generalization. Confidence intervals describe paired losses on those dates. Secondary tests are exploratory with no family-wise discovery claim.
5. Preserve these results and avoid further test-set optimization. A new confirmatory comparison should freeze the no-image, quality-only and area branches, compare real outages and separately retain the local flow feed where present. A minimum goal is a reproducible improvement over both controls in a new period. No dashboard or public-warning release is recommended.

### Reproducibility

The [run guide](RUNBOOK.md) describes execution order, software, output locations and tests. These are research scripts and stored predictions. A deployable inference bundle has not been built. Old pre-P0 estimates and proposals below, if reading the combined report, are historical records. The results in this section supersede proposals about what has actually been tested.
