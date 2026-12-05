# Reservoir and River Discharge Dataset

This HydroVision dataset supports hydrological monitoring and flood forecasting across 20 locations: six reservoir storage points and 14 river flow monitoring points.

## Data sources and coverage

| Country | Official source | Period | Frequency | Points |
|---|---|---|---|---:|
| Pakistan | [Federal Flood Commission (FFC)](https://ffc.gov.pk/) | 1982–2025 | Daily | 17 |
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

Reservoir level parameters apply to the six reservoir storage points. The remaining 14 points provide river discharge observations. Each monitoring location has a separate Excel worksheet.

## Monitoring locations

| Country | Point | Latitude | Longitude |
|---|---|---:|---:|
| Pakistan | Tarbela | 34.08970 | 72.69698 |
| Pakistan | Kalabagh | 32.92017 | 71.51907 |
| Pakistan | Chashma | 32.43677 | 71.38021 |
| Pakistan | Taunsa | 30.51295 | 70.84837 |
| Pakistan | Guddu | 28.41889 | 69.71328 |
| Pakistan | Sukkur | 27.68022 | 68.84562 |
| Pakistan | Kotri | 25.44246 | 68.31661 |
| Pakistan | Mangla | 33.14179 | 73.64290 |
| Pakistan | Rasul | 32.68291 | 73.51828 |
| Pakistan | Marala | 32.67244 | 74.46438 |
| Pakistan | Qadirabad | 32.31987 | 73.68616 |
| Pakistan | Trimmu | 31.14500 | 72.13000 |
| Pakistan | Panjnad | 29.34662 | 71.02019 |
| Pakistan | Balloki | 31.18996 | 73.88617 |
| Pakistan | Sidhnai | 30.57219 | 72.15742 |
| Pakistan | Sulemanki | 30.37811 | 73.86636 |
| Pakistan | Islam | 29.82704 | 72.54905 |
| India | Gobind Sagar-Bhakra | 31.38855077 | 76.53720479 |
| India | Pong | 31.99344125 | 76.05174080 |
| India | Thein-Ranjit Sagar | 32.48447018 | 75.76540312 |

Pakistani coordinates are project-selected Google Maps coordinates; Indian coordinates are from CWC.

## Dataset files

The intended companion files are the Pakistan FFC workbook (17 points), India CWC workbook (3 reservoirs), and the combined reservoir dataset documentation PDF. The workbooks contain organized source observations, not a model-ready preprocessed dataset.
