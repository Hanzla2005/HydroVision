# Historical HydroVision Reservoir, River Discharge & Weather Datasets

Official daily hydrological and meteorological observations across all **20 Indus Basin monitoring locations** (6 storage reservoirs + 14 river flow monitoring points), automatically ingested into `backend/storage/historical_hydro.db` on server startup.

## Directory Structure

### `reservoir/`
1. **`Pakistan_FFC_17_Points (1).xlsx`** — Official Federal Flood Commission (FFC), Pakistan (`1982–2025`, daily, 17 worksheets):
   - **3 Storage Reservoirs:** `Tarbela` (max `1550 ft`), `Chashma` (max `649 ft`), `Mangla` (max `1242 ft`) — `Date`, `Time`, `U/S (cusecs)`, `D/S (cusecs)`, `Reservoir Level (ft)`, `Maximum conservation level (ft)`.
   - **14 River Flow Points:** `Kalabagh`, `Taunsa`, `Guddu`, `Sukkur`, `Kotri`, `Rasul`, `Marala`, `Qadirabad`, `Trimmu`, `Panjnad`, `Balloki`, `Sidhnai`, `Sulemanki`, `Islam` — `Date`, `Time`, `U/S (cusecs)`, `D/S (cusecs)`.
2. **`India_CWC_3_Reservoirs (1).xlsx`** — Official Central Water Commission (CWC), India (`2001–2022`, daily, 3 worksheets):
   - `Gobind Sagar-Bhakra Reservoir` (FRL `512.06 m`), `Pong Reservoir` (FRL `423.67 m`), `Thein-Ranjit Sagar` (FRL `527.91 m`) — `Date`, `Reservoir Level (m)`, `Full Reservoir Level (m)`.

### `weather/`
Daily meteorological observations (`Date`, `RH2M` %, `T2M` °C, `Rain` mm/day) covering all 20 locations:
- `Indus_River.xlsx` (7 sheets), `Chenab_River.xlsx` (4 sheets), `Jhelum_River.xlsx` (2 sheets), `Ravi_River.xlsx` (2 sheets), `Sutlej_River.xlsx` (2 sheets) — `1982–2026`
- `Gobind_Ranjit_Sagar_Dam.xlsx`, `Pong_Dam.xlsx`, `Thein_Ranjit_Sagar_Dam.xlsx` — `2001–2026`
