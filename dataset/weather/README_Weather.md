# River Basin Weather Dataset

This HydroVision dataset provides daily weather data for the same 17 Pakistan monitoring points used in the reservoir and river discharge dataset. It supports rainfall forecasting and flood prediction across the Indus Basin rivers (Indus, Jhelum, Chenab, Ravi and Sutlej).

## Data source and coverage

| Item | Details |
|---|---|
| Source | [NASA POWER](https://power.larc.nasa.gov/) (Prediction of Worldwide Energy Resources), NASA Langley Research Center |
| Underlying model | MERRA-2 reanalysis (NASA GMAO) |
| Period | 1982–2025 |
| Frequency | Daily |
| Points | 17 (Pakistan) and 3 (India) |
| Spatial resolution | 0.5° latitude × 0.625° longitude (about 50 km grid) |
| Date format | DD/MM/YYYY |

NASA POWER is a free, openly available service. Its daily meteorological data starts on 1 January 1981 and is kept close to real time. Values are model-based (reanalysis), not readings from a ground weather station, and each value represents the average of a grid cell. Stations that lie close together can fall in the same grid cell and may therefore show very similar values.

## Parameters

| Column | Description | Unit |
|---|---|---|
| Date | Calendar date | DD/MM/YYYY |
| T2M | Air temperature at 2 metres above the ground | °C |
| RH2M | Relative humidity at 2 metres above the ground | % |
| Rain | Daily precipitation (NASA POWER corrected precipitation, PRECTOTCORR) | mm/day |

Some files also contain the helper columns YEAR and DOY (day of the year). These repeat information already in Date and are not needed as model inputs.

## Monitoring locations

| Country | River | Point | Latitude | Longitude |
|---|--- | --- |---:|---:|
| Pakistan | Indus | Tarbela | 34.08970 | 72.69698 |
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

Coordinates are the project-selected Google Maps coordinates of each point, the same as in the reservoir and river discharge dataset.

## Dataset files

The dataset is organised as five Excel workbooks, one per river: `Indus_River.xlsx`, `Jhelum_River.xlsx`, `Chenab_River.xlsx`, `Ravi_River.xlsx` and `Sutlej_River.xlsx`. Each station has its own worksheet. The workbooks contain the downloaded NASA POWER values, not a model-ready preprocessed dataset. Rows with missing values should be checked and cleaned before modelling.

## Acknowledgement

NASA asks that publications using POWER data include this statement: "These data were obtained from the NASA Langley Research Center POWER Project funded through the NASA Earth Science Directorate Applied Science Program."
