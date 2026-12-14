# HydroVision 21-point forecasting experiment

**96/96 pooled cells completed final testing.** Validation completed for 96 cells across four configurations, six families and four modelling groups.

## Execution and preprocessing

| Configuration | Family | Validation groups | Test groups |
| --- | --- | --- | --- |
| C1 | Climatology | 4 | 4 |
| C1 | LSTM | 4 | 4 |
| C1 | LightGBM | 4 | 4 |
| C1 | N-BEATS | 4 | 4 |
| C1 | Persistence | 4 | 4 |
| C1 | XGBoost | 4 | 4 |
| C2 | Climatology | 4 | 4 |
| C2 | LSTM | 4 | 4 |
| C2 | LightGBM | 4 | 4 |
| C2 | N-BEATS | 4 | 4 |
| C2 | Persistence | 4 | 4 |
| C2 | XGBoost | 4 | 4 |
| C3 | Climatology | 4 | 4 |
| C3 | LSTM | 4 | 4 |
| C3 | LightGBM | 4 | 4 |
| C3 | N-BEATS | 4 | 4 |
| C3 | Persistence | 4 | 4 |
| C3 | XGBoost | 4 | 4 |
| C4 | Climatology | 4 | 4 |
| C4 | LSTM | 4 | 4 |
| C4 | LightGBM | 4 | 4 |
| C4 | N-BEATS | 4 | 4 |
| C4 | Persistence | 4 | 4 |
| C4 | XGBoost | 4 | 4 |

| Configuration | Train origins | Used by learned fits | Validation origins | Test origins |
| --- | --- | --- | --- | --- |
| C1 | 310,927 | 62,205 | 68,968 | 81,866 |
| C2 | 69,766 | 13,970 | 15,135 | 17,992 |
| C3 | 310,927 | 62,205 | 68,968 | 81,866 |
| C4 | 310,927 | 62,205 | 68,968 | 81,866 |

| Country | Train | Validation | Test |
| --- | --- | --- | --- |
| Pakistan | 1982–2012 | 2013–2018 | 2019–2025 |
| India | 2001–2015 | 2016–2018 | 2019–2022 |

The local audit found 21 stations and 41 target series. Pakistan matches the handoff hash. India differs from the audit copy in the handoff and matches the Phase I archive hash. Its three reservoir-level columns explicitly declare metres. Pakistani reservoir levels were converted from feet using 0.3048. Discharge is in cusecs. Nowshera contributes downstream discharge only. [Phase I source fingerprints](https://github.com/Hanzla2005/HydroVision/blob/8092b315038a20557839f9e0570cf19136b7d906/phase_1/reservoir_flow_forecasting/results/source_hashes.csv)

QC accepted **528,610** of **634,803** series-days. Within-date selection uses the earliest recorded time. A date without a recorded time stays at date precision. Duplicate agreement is resolved independently by parameter. Conflicts and uncertain markers remain missing and retain cell provenance. The range screens are provisional source-review rules. [Phase I QC screens](https://github.com/Hanzla2005/HydroVision/blob/8092b315038a20557839f9e0570cf19136b7d906/phase_1/reservoir_flow_forecasting/scripts/02_preprocessing.py)

| Daily QC result | Series-days |
| --- | --- |
| accepted | 528,610 |
| uncertain_marker | 92,021 |
| missing_measurement | 13,961 |
| level_range_review | 120 |
| conflicting_numeric | 49 |
| no_source_record | 38 |
| uncertain_marker_with_numeric | 3 |
| extreme_flow_review | 1 |

Inputs use a two-day causal carry and then a training-median fill. Models that accept auxiliary channels receive the original observation mask and capped reading age. Each origin and all endpoints lie in its assigned split. Each origin and endpoint is an accepted reading. The 30-day input can use preceding-block history and requires at least 21 accepted days. All models within a configuration use the same test origins.

Strict monsoon C2 retains **22.0%** of C1 test origins. Each year permits up to 72 complete-data origins from June 30 to September 9. Early June and late September origin performance remain unmeasured by C2. The number of station/configuration/split combinations with zero eligible origins is **0**.

C3 uses all 20 graph edges across 14 potential recipients. Parent readings enter with a one-day availability lag. Pakistani downstream discharge and Indian level proxies remain distinct. Indian transforms use the Pakistani 2012 training cutoff, and after Indian coverage ends in 2022 the proxies use explicit missing context. The connected subset is defined by graph membership and can contain unavailable parent readings. Persistence, climatology and N-BEATS use own history. [NDMA routing map](https://ndma.gov.pk/public/storage/plans/June2025/yMhAUWuWvqAWSzGylIbY.pdf) [Indian basin description](https://bbmb.gov.in/indus-basin.htm)

| C3 test group | Connected origins | Connected origins with a real parent reading in history |
| --- | --- | --- |
| India level (m) | 0 | 0 |
| Pakistan downstream (cusecs) | 21,117 | 19,919 |
| Pakistan upstream (cusecs) | 33,994 | 31,913 |
| Pakistan level (m) | 2,460 | 2,460 |

C4 applies training-only label weights of 1/3/5 at the station q90 and q95. Equal thresholds omit the middle tier and constant series use unit weights. These thresholds mark high observations and levels. Fit contributions are balanced by station sample count. Validation gives each station and endpoint equal weight after dividing MAE by its fixed training scale, with no event weighting.

Learned models use every fifth eligible training origin per station, seed 42, and a CPU-only PyTorch build. The trees have separate endpoint boosters. The LSTM includes station identity and predicts changes from the origin reading. The generic N-BEATS head has 21 positions supervised only at the requested leads. It pools scaled univariate histories without station, mask or age channels. [N-BEATS paper](https://arxiv.org/abs/1905.10437)

## Held-out results

NMAE divides MAE by the absolute mean observed value. Persistence skill is 1 minus MAE divided by persistence MAE. Undefined metrics are blank in the CSVs. Group errors are macro-averaged over stations within each country/parameter group. Signed bias is forecast minus observed.

The saved test files contain **4,744,620** endpoint forecasts. Among learned discharge forecasts, **3,443** values were negative. The reported scores use the saved unconstrained predictions.

### C1 validation winners

| Group | Validation winner | Day | MAE | Persistence MAE | Bias | Skill |
| --- | --- | --- | --- | --- | --- | --- |
| India level (m) | XGBoost | 3 | 0.402 | 0.466 | -0.167 | 0.131 |
| India level (m) | XGBoost | 7 | 0.759 | 1.036 | -0.344 | 0.255 |
| India level (m) | XGBoost | 21 | 2.188 | 2.856 | -1.119 | 0.216 |
| Pakistan downstream (cusecs) | N-BEATS | 3 | 11,195.358 | 10,845.589 | -2,634.115 | -0.039 |
| Pakistan downstream (cusecs) | N-BEATS | 7 | 15,555.230 | 16,493.907 | -4,845.115 | 0.059 |
| Pakistan downstream (cusecs) | N-BEATS | 21 | 21,543.576 | 27,057.765 | -7,482.133 | 0.198 |
| Pakistan upstream (cusecs) | N-BEATS | 3 | 9,825.752 | 9,283.838 | -2,697.837 | -0.052 |
| Pakistan upstream (cusecs) | N-BEATS | 7 | 13,554.423 | 14,143.553 | -2,863.250 | 0.045 |
| Pakistan upstream (cusecs) | N-BEATS | 21 | 19,357.996 | 23,921.951 | -7,010.650 | 0.177 |
| Pakistan level (m) | N-BEATS | 3 | 0.741 | 0.791 | +0.122 | 0.036 |
| Pakistan level (m) | N-BEATS | 7 | 1.337 | 1.604 | -0.126 | 0.139 |
| Pakistan level (m) | N-BEATS | 21 | 3.358 | 3.860 | -0.499 | 0.124 |

### C2 versus C1 on strict monsoon origins

Changes below subtract C1 on identical origins. Negative values denote lower error. Paired tail errors use the common C1 training q95 threshold. All leads and both C3 subsets are in the paired CSV files.

| Day-21 group | Family | Stations | Origins | Tail origins | Δ MAE | Δ tail MAE |
| --- | --- | --- | --- | --- | --- | --- |
| Pakistan upstream (cusecs) | LightGBM | 17 | 8,556 | 1,199 | -2,540.375 | -12,569.002 |
| Pakistan upstream (cusecs) | XGBoost | 17 | 8,556 | 1,199 | -2,738.391 | -15,713.617 |
| Pakistan upstream (cusecs) | LSTM | 17 | 8,556 | 1,199 | -393.781 | -657.278 |
| Pakistan upstream (cusecs) | N-BEATS | 17 | 8,556 | 1,199 | -1,947.953 | -10,965.726 |
| Pakistan downstream (cusecs) | LightGBM | 18 | 7,410 | 955 | -1,558.139 | -13,765.655 |
| Pakistan downstream (cusecs) | XGBoost | 18 | 7,410 | 955 | -743.260 | -16,191.885 |
| Pakistan downstream (cusecs) | LSTM | 18 | 7,410 | 955 | -566.908 | +3,463.016 |
| Pakistan downstream (cusecs) | N-BEATS | 18 | 7,410 | 955 | -1,245.838 | -15,216.677 |
| Pakistan level (m) | LightGBM | 3 | 1,508 | 527 | -0.508 | +0.166 |
| Pakistan level (m) | XGBoost | 3 | 1,508 | 527 | -1.055 | -0.450 |
| Pakistan level (m) | LSTM | 3 | 1,508 | 527 | -2.786 | -2.178 |
| Pakistan level (m) | N-BEATS | 3 | 1,508 | 527 | -0.321 | +0.587 |
| India level (m) | LightGBM | 3 | 518 | 91 | -1.008 | +0.028 |
| India level (m) | XGBoost | 3 | 518 | 91 | -0.771 | +0.815 |
| India level (m) | LSTM | 3 | 518 | 91 | -2.391 | -4.125 |
| India level (m) | N-BEATS | 3 | 518 | 91 | -2.379 | -2.898 |

Across the three leads, overall MAE improved in **39/48** group/family comparisons and tail MAE improved in **27/48** comparisons with a defined tail error.

### C3 versus C1 at connected stations

Changes below subtract C1 on identical origins. Negative values denote lower error. Paired tail errors use the common C1 training q95 threshold. All leads and both C3 subsets are in the paired CSV files.

| Day-21 group | Family | Stations | Origins | Tail origins | Δ MAE | Δ tail MAE |
| --- | --- | --- | --- | --- | --- | --- |
| Pakistan upstream (cusecs) | LightGBM | 14 | 33,994 | 1,166 | -350.915 | -3,915.792 |
| Pakistan upstream (cusecs) | XGBoost | 14 | 33,994 | 1,166 | -266.248 | -1,548.957 |
| Pakistan upstream (cusecs) | LSTM | 14 | 33,994 | 1,166 | -84.253 | -7,487.154 |
| Pakistan downstream (cusecs) | LightGBM | 14 | 21,117 | 790 | -534.010 | -2,338.254 |
| Pakistan downstream (cusecs) | XGBoost | 14 | 21,117 | 790 | -585.342 | -3,705.112 |
| Pakistan downstream (cusecs) | LSTM | 14 | 21,117 | 790 | -165.895 | -3,832.130 |
| Pakistan level (m) | LightGBM | 1 | 2,460 | 57 | -0.022 | -0.177 |
| Pakistan level (m) | XGBoost | 1 | 2,460 | 57 | -0.021 | -0.211 |
| Pakistan level (m) | LSTM | 1 | 2,460 | 57 | -0.115 | -0.216 |

Across the three leads, overall MAE improved in **27/27** group/family comparisons and tail MAE improved in **22/27** comparisons with a defined tail error.

The connected Pakistani level result comes from Chashma alone. The day-21 discharge reductions are smaller than the corresponding tail-error reductions in this run.

### C4 versus C1 overall and at the high tail

Changes below subtract C1 on identical origins. Negative values denote lower error. Paired tail errors use the common C1 training q95 threshold. All leads and both C3 subsets are in the paired CSV files.

| Day-21 group | Family | Stations | Origins | Tail origins | Δ MAE | Δ tail MAE |
| --- | --- | --- | --- | --- | --- | --- |
| Pakistan upstream (cusecs) | LightGBM | 17 | 41,528 | 1,387 | +2,309.665 | -25,204.720 |
| Pakistan upstream (cusecs) | XGBoost | 17 | 41,528 | 1,387 | +3,107.316 | -37,200.575 |
| Pakistan upstream (cusecs) | LSTM | 17 | 41,528 | 1,387 | +3,371.733 | -21,606.630 |
| Pakistan upstream (cusecs) | N-BEATS | 17 | 41,528 | 1,387 | +1,091.204 | -15,406.489 |
| Pakistan downstream (cusecs) | LightGBM | 18 | 30,955 | 1,183 | +5,836.613 | -37,212.996 |
| Pakistan downstream (cusecs) | XGBoost | 18 | 30,955 | 1,183 | +6,022.539 | -43,346.129 |
| Pakistan downstream (cusecs) | LSTM | 18 | 30,955 | 1,183 | +5,579.090 | -22,223.083 |
| Pakistan downstream (cusecs) | N-BEATS | 18 | 30,955 | 1,183 | +4,935.647 | -32,371.691 |
| Pakistan level (m) | LightGBM | 3 | 7,338 | 742 | -0.045 | -0.541 |
| Pakistan level (m) | XGBoost | 3 | 7,338 | 742 | -0.141 | -1.141 |
| Pakistan level (m) | LSTM | 3 | 7,338 | 742 | +0.007 | -0.971 |
| Pakistan level (m) | N-BEATS | 3 | 7,338 | 742 | -0.053 | -0.381 |
| India level (m) | LightGBM | 3 | 2,045 | 168 | -0.191 | -1.608 |
| India level (m) | XGBoost | 3 | 2,045 | 168 | +0.098 | -0.985 |
| India level (m) | LSTM | 3 | 2,045 | 168 | -0.043 | -0.514 |
| India level (m) | N-BEATS | 3 | 2,045 | 168 | -0.876 | -1.803 |

Across the three leads, overall MAE improved in **14/48** group/family comparisons and tail MAE improved in **45/48** comparisons with a defined tail error.

Overall MAE rose while tail MAE fell in **31/48** comparisons.

### Learning curves, bias and weak stations

Neural checkpoints selected epochs **1–14**. **6/32** selected the final allowed epoch. The curves mark each selected round or epoch.

Among C4 neural discharge fits, **3/4** selected epoch one under the unweighted validation criterion.

Tree heads selected rounds **16–55**. **45/96** selected the cap of 55.

C1 skill declined from day 3 to day 21 in **1/16** learned family/group comparisons. At day 21, **1/16** were below persistence. Relative skill can rise with lead as persistence also degrades.

Absolute C1 MAE increased from day 3 to day 21 in **16/16** learned family/group comparisons.

| Station | Group | Family | Origins | MAE | Bias | Skill |
| --- | --- | --- | --- | --- | --- | --- |
| Pong | India level (m) | N-BEATS | 340 | 3.142 | -2.657 | -0.319 |
| Islam | Pakistan upstream (cusecs) | XGBoost | 1555 | 8,894.414 | +1,466.744 | -0.314 |
| Thein-Ranjit Sagar | India level (m) | N-BEATS | 1179 | 2.940 | -0.274 | -0.081 |
| Rasul | Pakistan downstream (cusecs) | XGBoost | 712 | 8,881.049 | +4,873.280 | -0.026 |
| Gobind Sagar-Bhakra | India level (m) | N-BEATS | 526 | 3.499 | -1.577 | -0.009 |
| Nowshera | Pakistan downstream (cusecs) | XGBoost | 2532 | 12,378.561 | -977.505 | 0.008 |
| Mangla | Pakistan upstream (cusecs) | XGBoost | 2532 | 9,677.841 | +1,344.162 | 0.015 |
| Tarbela | Pakistan level (m) | LSTM | 2452 | 5.667 | -2.461 | 0.024 |

The weak-station trace depicts the 120-day span with the most eligible target dates at the station with the lowest C1 day-21 learned-model skill.

## Limitations and next experiments

The results are descriptive and use one seed, 55 maximum tree rounds and 14 maximum neural epochs. Monsoon-only training is sparse. Tail support, missing observations and possible in-range source errors vary by station. Neither canal operations nor measured travel times are represented. Weather and operational forecasts are outside this input set.

The range QC quarantined the four gross readings named in the handoff, including Qadirabad's 1,910,019,000-cusec reading. The broad 5-million-cusec screen retained, for example, Chashma's 4,762,000-cusec downstream reading on 2010-08-19 and Taunsa's 3,369,100-cusec downstream reading on 2019-08-15. Their values remain open to source verification. The experiment applies the frozen screen without retrospective changes based on test errors.

Reconcile quality flags and suspicious in-range readings with the source agencies. Repeat this chronology across seeds to assess sensitivity to training stride and epoch caps. Estimate uncertainty with blocks of time, evaluate separate C3 discharge and level-proxy ablations, and assess C4 with event peak magnitude, timing and false-alarm measures.

## Artifacts (original local run; not all files included in this archive)

- Station metrics (`station_metrics.csv`) and group metrics (`group_metrics.csv`)
- Paired station metrics (`paired_station_metrics.csv`), paired group deltas (`paired_group_deltas.csv`) and learning curves (`learning_curves.csv`)
- [Execution statuses](statuses.csv), fingerprints (`fingerprints.json`), frozen QC and model policy (`experiment_policy.json`), hardware (`hardware.json`) and verification (`verification.json`)
- Sample counts (`sample_counts.csv`), transforms (`transforms.json`), daily data (`daily.parquet`), QC totals (`qc_counts.csv`), rejected or unselected cells (`rejected_cells.parquet`) and sample manifest (`sample_manifest.parquet`)
- C1 skill (`plots/c1_skill.png`), paired changes (`plots/paired_day21.png`), learning curves (`plots/learning_curves.png`) and weak-station forecast trace (`plots/worst_skill_trace.png`)
- Checkpoints and per-origin validation/test predictions are organized under cells/<configuration>/<group>/<family>/.