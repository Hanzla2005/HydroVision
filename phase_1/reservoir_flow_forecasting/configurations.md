# Configuration definitions

All nonrandom configurations require the origin and the entire forecast target interval to belong to the same split before special holdout filters. The historical input window may include earlier dates, including previous split observations available at forecast origin. Common 3/7/21 endpoints are observed; A uses 3/7 only. Random seed 42.

| ID | Exact implemented split | Interpretation |
|---|---|---|
| A | Day 21 onward test; days 1–20 in Mar/Jun/Sep/Dec validation, other months train | Retrospective; 7-day maximum, no 21-day results |
| A21 | 84-day blocks anchored 1982-01-01, last 28 days test; first 56 days validation in every fourth block, otherwise train | Retrospective revised block design |
| B | June and December test; May and November validation; remaining months train | Retrospective month holdout |
| C | India through 2015 train, 2016–18 val, 2019–22 test; Pakistan through 2012 train, 2013–18 val, 2019–25 test | Primary chronological |
| D_original | Five-year cycles anchored India 2001/Pakistan 1982; years 1–3 train, year 4 validation, year 5 test | Retrospective |
| D | Expanding train ends 2009/2012/2015; following three years validation, next three years test | Three chronological folds |
| E_original | July–September test, October–November validation, remaining months train | Retrospective monsoon |
| E | C with monsoon test interval restriction | Chronological monsoon |
| F | Random station-date windows: 56% train, 14% validation, 30% test | Intentional unpurged overlap diagnostic |
| G | C with Pong (India), Kalabagh, Sukkur, Rasul, Trimmu, Sulemanki (Pakistan) held out from development; test on held-out stations | Spatial + chronological, Pakistani level N/A |
| H | C with same-country historical other-station context | Chronological context; not verified river topology |

Validation allocations are explicit modifications to the earlier experimental design. A21 is not equivalent to A. Cross-configuration scores are not directly comparable as test distributions differ.

## Actual origin counts

| Run | Train | Validation | Test |
|---|---:|---:|---:|
| A | 131367 | 66275 | 52389 |
| A21 | 139651 | 46829 | 37428 |
| B | 252199 | 23017 | 22556 |
| C | 300706 | 66798 | 79334 |
| D_original | 265889 | 90179 | 78561 |
| D fold 1 | 264931 | 32827 | 34758 |
| D fold 2 | 298344 | 34758 | 33733 |
| D fold 3 | 333641 | 33733 | 34806 |
| E_original | 225043 | 47117 | 98676 |
| E | 300706 | 66798 | 17256 |
| F | 250655 | 62673 | 134650 |
| G | 228269 | 48614 | 21255 |
| H | 300706 | 66798 | 79334 |

Counts are overlapping forecast origins, not independent observations. See executable [configuration engine](scripts/04_configuration_engine.py) for exact eligibility rules.
