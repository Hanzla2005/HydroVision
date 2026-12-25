# Reservoir and River Discharge Dataset

This HydroVision dataset supports hydrological monitoring and flood forecasting across 21 locations in the revised dataset: six reservoir storage points and 15 river flow monitoring points. The previous 20-location release is retained for Phase I reproducibility.

## Data sources and coverage

| Country | Official source | Period | Frequency | Points |
|---|---|---|---|---:|
| Pakistan | [Federal Flood Commission (FFC)](https://ffc.gov.pk/) | 1982–2025 | Daily | 18 |
| India | [Central Water Commission (CWC)](https://cwc.gov.in/) | 2001–2025 | Daily | 3 |

Pakistan data was obtained through an official request to the government department. The India series combines CWC observations, station CSVs and weekly records. Daily coverage includes estimates. These sources were selected for their authority, historical coverage and relevance to the project.

## Parameters

| Parameter | Pakistan | India |
|---|---|---|
| Date | Daily | Daily |
| Observation time | HHMM | — |
| Upstream discharge | Cusecs | — |
| Downstream discharge | Cusecs | — |
| Reservoir level | Feet (ft) | Metres (m) |
| Maximum reservoir level | Feet (ft) | Metres (m) |

Reservoir level parameters apply to the six reservoir storage points. The remaining 15 points provide river discharge observations. Pakistan uses one worksheet per location. India uses one CSV keyed by date and reservoir.

## Monitoring locations

| Country | River | Point | Latitude | Longitude |
|---|--- | --- |---:|---:|
| Pakistan | Indus | Tarbela | 34.08970 | 72.69698 |
| Pakistan | Kabul | Nowshera | 34.00691 | 71.97766 |
| Pakistan | Indus | Kalabagh | 32.92017 | 71.51907 |
| Pakistan | Indus | Chashma | 32.43677 | 71.38021 |
| Pakistan | Indus | Taunsa | 30.51295 | 70.84837 |
| Pakistan | Indus | Guddu | 28.41889 | 69.71328 |
| Pakistan | Indus |Sukkur | 27.68022 | 68.84562 |
| Pakistan | Indus | Kotri | 25.44246 | 68.31661 |
| Pakistan | Jhelum | Mangla | 33.14179 | 73.64290 |
| Pakistan | Jhelum | Rasul | 32.68291 | 73.51828 |
| Pakistan | Chenab | Marala | 32.67244 | 74.46438 |
| Pakistan | Chenab | Qadirabad | 32.31987 | 73.68616 |
| Pakistan | Chenab | Trimmu | 31.14500 | 72.13000 |
| Pakistan | Chenab | Panjnad | 29.34662 | 71.02019 |
| Pakistan | Ravi | Balloki | 31.18996 | 73.88617 |
| Pakistan | Ravi | Sidhnai | 30.57219 | 72.15742 |
| Pakistan | Sutlej | Sulemanki | 30.37811 | 73.86636 |
| Pakistan | Sutlej |Islam | 29.82704 | 72.54905 |
| India | Sutlej | Gobind Sagar-Bhakra | 31.38855077 | 76.53720479 |
| India | Beas | Pong | 31.99344125 | 76.05174080 |
| India | Ravi |Thein-Ranjit Sagar | 32.48447018 | 75.76540312 |

Pakistani coordinates are project-selected Google Maps coordinates; Indian coordinates are from CWC. Nowshera uses the project-provided coordinates (34.00691, 71.97766).

## Dataset files

- Revised Pakistan dataset: `Pakistan_FFC_18_Points.xlsx` (18 worksheets; combined workbook prepared, binary upload pending).
- Previous Pakistan dataset: `Pakistan_FFC_17_Points.xlsx` (retained for reproducibility of Phase I experiments).
- [India daily reservoir levels, 2001–2025](India_3_Reservoirs_Final_2001_2025.csv) for Bhakra, Pong and Thein.
- [Original India CWC workbook, 2001–2022](https://github.com/Hanzla2005/HydroVision/blob/fca1e92a797305cc48a42faea7ce2adeaf19407e/dataset/reservoir/India_CWC_3_Reservoirs.xlsx) for reproducing earlier experiments.
- Existing combined dataset documentation PDF describes the previous 20-location release.

## India daily reservoir levels

The CSV contains 27,393 rows from 1 January 2001 through 31 December 2025, with 9,131 dates per reservoir. All elevations are in metres. Use `Reconstructed_m` for a continuous historical series. For observed validation targets, filter to `Use_for_validation = True` and use `Reported_m` (23,640 rows).

### Reading sources and methods

The primary inputs are CWC Excel records through 2022 and station CSVs from 2023 onwards. Station levels in feet were multiplied by 0.3048. Weekly Excel readings fill missing source values. A daily row can therefore contain a weekly observation or an estimate.

| Status | Rows | How the final level was obtained |
|---|---:|---|
| Reported | 23,647 | The source reading was retained. Seven rows with weekly conflicts are excluded from validation. |
| Interpolated | 3,723 | Shape-preserving cubic interpolation (PCHIP) filled gaps between readings. |
| Flagged replacement | 8 | PCHIP replaced a suspected spike. The original value remains available for review. |
| Extrapolated | 15 | The slope of the final two readings was extended over 27–31 December 2025 for each reservoir. |

### Column guide

| Columns | Meaning |
|---|---|
| `Date`, `Reservoir` | Unique daily key in YYYY-MM-DD format and station name. |
| `Reported_m`, `Reconstructed_m` | Source level, blank if missing, and complete daily level after reconstruction. |
| `Status`, `Method` | Reading category above and calculation used. |
| `Reading_source` | CWC Excel, CSV daily, CSV weekly, Weekly Excel or Missing. |
| `Gap_days` | Total length of the consecutive missing or flagged interval, repeated on every day of that interval. Zero for retained readings. |
| `Last_reported_m`, `Age_days` | Most recent accepted source level and days since that reading. |
| `Next_reading_days` | Days until the next accepted reading. Zero on retained readings and blank beyond the final observation. |
| `Flagged_CWC` | Marks a suspected spike that was replaced. |
| `FRL_reference_m` | Full Reservoir Level reference for the station. |
| `Weekly_reference_m`, `Weekly_conflict_gt_0_5m` | Weekly comparison level and whether the absolute difference from the source reading exceeds 0.5 m. |
| `Use_for_validation` | True for retained source readings without a weekly conflict. |

For example, Thein has a three-day gap on 15–17 September 2013. Each row has `Gap_days = 3`. Over those days, `Age_days` rises from 1 to 3 and `Next_reading_days` falls from 3 to 1.

**Forecasting caution** — PCHIP uses later observations. Split by time before filling gaps and build predictors only from information available at the forecast date. Exclude future-dependent fields such as `Next_reading_days` and total gap length from live predictors.

### Nowshera addition

Nowshera (Nowshera Bridge, Kabul River) is extracted from the annual worksheets in the FFC source workbook `Daily Discharge Data From 1982 To 2025.xlsx`. Its only reported measurement series is downstream discharge (cusecs), alongside date and observation time. The revised sheet contains 16,083 dated source rows, including 15,384 numeric discharge records. Source missing-value markers, including literal `#REF!` markers, and duplicate dates are retained for preprocessing; dates outside the corresponding annual sheet year are excluded. No upstream discharge or reservoir level is fabricated. The existing 17 worksheets are unchanged.

The historical Phase I results were generated using 17 Pakistani points and 3 Indian points, not the revised 21-location dataset; their source hashes and results must remain unchanged. New experiments must be rerun using the revised dataset.
