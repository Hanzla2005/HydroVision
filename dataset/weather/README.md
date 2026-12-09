# Weather Dataset

Daily weather data for **20 HydroVision sites: 17 in Pakistan and 3 in India**. These are the same sites used in the reservoir and river discharge dataset.

## Coverage

| Country | Sites | Excel files | Dates in source files |
|---|---:|---:|---|
| Pakistan | 17 | 5 river workbooks | 1 Jan 1982 to Sep/Oct 2026 |
| India | 3 | 3 site workbooks | 1 Jan 2001 to 15 Oct 2026 |
| **Total** | **20** | **8** | Daily data |

Source: [NASA POWER](https://power.larc.nasa.gov/). Some final rows contain `-999` missing-value flags.

## Files

| Folder | File | Sites |
|---|---|---:|
| Pakistan_Weather_Combine_17_points | Chenab_River.xlsx | 4 |
| Pakistan_Weather_Combine_17_points | Indus_River.xlsx | 7 |
| Pakistan_Weather_Combine_17_points | Jhelum_River.xlsx | 2 |
| Pakistan_Weather_Combine_17_points | Ravi_River.xlsx | 2 |
| Pakistan_Weather_Combine_17_points | Sutlej_River.xlsx | 2 |
| Indian_weather_Combine_3_points | Gobind_Ranjit_Sagar_Dam.xlsx | 1 |
| Indian_weather_Combine_3_points | Pong_Dam.xlsx | 1 |
| Indian_weather_Combine_3_points | Thein_Ranjit_Sagar_Dam.xlsx | 1 |

Each site has its own worksheet with four columns: `Date`, `RH2M`, `T2M` and `Rain`.

## Parameters

| Column | Description | Unit |
|---|---|---|
| Date | Calendar date | Date |
| T2M | Air temperature at 2 metres | °C |
| RH2M | Relative humidity at 2 metres | % |
| Rain | Daily precipitation (PRECTOTCORR) | mm/day |

## Monitoring locations

| Country | River | Point | Latitude | Longitude |
|---|--- | --- |---:|---:|
| Pakistan | Indus | Tarbela | 34.08970 | 72.69698 |
| Pakistan | Indus | Kalabagh | 32.92017 | 71.51907 |
| Pakistan | Indus | Chashma | 32.43677 | 71.38021 |
| Pakistan | Indus | Taunsa | 30.51295 | 70.84837 |
| Pakistan | Indus | Guddu | 28.41889 | 69.71328 |
| Pakistan | Indus | Sukkur | 27.68022 | 68.84562 |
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
| Pakistan | Sutlej | Islam | 29.82704 | 72.54905 |
| India | Sutlej | Gobind Sagar-Bhakra | 31.38855077 | 76.53720479 |
| India | Beas | Pong | 31.99344125 | 76.05174080 |
| India | Ravi | Thein-Ranjit Sagar | 32.48447018 | 75.76540312 |

Coordinates are the project-selected Google Maps coordinates of each point, the same as in the reservoir and river discharge dataset.

## Current experiment coverage

The saved [Phase I rainfall experiment](../../phase_1/weather_forecasting/scripts/Rainfall_Forecast_All_Stations.ipynb) used **17 Pakistani sites**, loaded from the five river workbooks. Its common data period is **1 Jan 1982 to 19 Sep 2026**, or **16,333 days per site**.

The three Indian site files are present in this dataset but are **not included in the saved experiment results**. A 20-site experiment requires loading these files and running the models for those sites. See the [weather experiment README](../../phase_1/weather_forecasting/) for the recorded run coverage.

## Acknowledgement

NASA asks that publications using POWER data include this statement: "These data were obtained from the NASA Langley Research Center POWER Project funded through the NASA Earth Science Directorate Applied Science Program."
