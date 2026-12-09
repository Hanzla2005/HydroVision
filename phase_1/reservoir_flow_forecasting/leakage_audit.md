# Leakage controls and evidence

- Raw file integrity: [SHA-256 fingerprints](results/source_hashes.csv); data audit and preprocessing scripts verify sources.
- Duplicates resolved by daily series key before splitting. Ambiguous values remain missing. No imputed labels.
- Chronological C/D/E/G/H: target intervals are split-contained; training precedes validation/test within the model group. G excludes held-out stations from fitting. Historical observations at or before forecast origin are allowed.
- Input filling is causal within each lookback, and fallback median, scaling and high-flow threshold are fitted on training observations only. Historical cross-station context is not future data.
- Model tuning and early stopping use validation, not test. All model families share evaluation origins within each configuration/group.
- F intentionally has overlapping random windows. Retrospective A/A21/B/D_original/E_original can train on dates after test origins. Train-only scaling does not remove these split-design limitations.
- Same-day observations are assumed available at forecast origin; actual publication delays not audited.
- Configuration G tests spatial generalization only for available held-out targets; Pakistan level is N/A.

## Archived evidence

- [Baseline fit audit — 520 rows](results/baselines/feature_fit_audit.csv)
- [ML fit audit — 1,015 rows](results/machine_learning/fit_audit.csv)
- [DL configuration C fit audit — 504 rows](results/deep_learning/fit_audit_C.csv)
- [ML group status](results/machine_learning/group_status.csv)
- [DL group status](results/deep_learning/group_status.csv)

The uploaded full DL fit audit was previously reviewed (6,090 records); the C subset is archived here. These are pipeline-generated audit records, not an independent formal proof of absence of leakage. Full split-level leakage count CSVs were generated locally by stage 04 but not supplied for this repository snapshot. Source quality issues and post hoc test inspection constrain subsequent optimization. No claim that every configuration is leakage-free.
