# Reservoir and River Discharge Dataset

This HydroVision dataset supports hydrological monitoring and flood forecasting across 21 locations in the revised dataset: six reservoir storage points and 15 river flow monitoring points. The previous 20-location release is retained for Phase I reproducibility.

## Data sources and coverage

| Country | Official source | Period | Frequency | Points |
|---|---|---|---|---:|
| Pakistan | [Federal Flood Commission (FFC)](https://ffc.gov.pk/) | 1982–2025 | Daily | 18 |
| India | [Central Water Commission (CWC)](https://cwc.gov.in/) | 2001–2022 | Daily | 3 |

Pakistan data was obtained through an official request to the government department. Indian reservoir observations are sourced from CWC. These sources were selected for their authority, historical coverage and relevance to the project.

## Parameters

| Parameter | Pakistan | India |
|---|---|---|
| Date | Daily | Daily |
| Observation time | HHMM | — |
| Upstream discharge | Cusecs | — |
| Downstream discharge | Cusecs | — |
| Reservoir level | Feet (ft) | Metres (m) |
| Maximum reservoir level | Feet (ft) | Metres (m) |

Reservoir level parameters apply to the six reservoir storage points. The remaining 15 points provide river discharge observations. Each monitoring location has a separate Excel worksheet.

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
- India CWC workbook: 3 reservoirs, unchanged.
- Existing combined dataset documentation PDF describes the previous 20-location release.

The workbooks contain organized source observations, not a model-ready preprocessed dataset.

### Nowshera addition

Nowshera (Nowshera Bridge, Kabul River) is extracted from the annual worksheets in the FFC source workbook `Daily Discharge Data From 1982 To 2025.xlsx`. Its only reported measurement series is downstream discharge (cusecs), alongside date and observation time. The revised sheet contains 16,083 dated source rows, including 15,384 numeric discharge records. Source missing-value markers, including literal `#REF!` markers, and duplicate dates are retained for preprocessing; dates outside the corresponding annual sheet year are excluded. No upstream discharge or reservoir level is fabricated. The existing 17 worksheets are unchanged.

The historical Phase I results were generated using 17 Pakistani points and 3 Indian points, not the revised 21-location dataset; their source hashes and results must remain unchanged. New experiments must be rerun using the revised dataset.
