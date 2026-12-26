# HydroVision — Indus Basin Flood Monitoring & Research Platform

**Live Deployment:** https://floodlens-ai-olive.vercel.app

HydroVision is a full-stack hydrological monitoring, river connectivity visualization, and research evaluation platform for the **Indus River Basin**, built with **React + TypeScript + Tailwind CSS + Leaflet / Google Maps** and a **Python FastAPI + SQLite** backend deployed on **Vercel Services (Fluid Compute)**.

---

## Key Features

### 1. 21-Location Indus Basin Hydrological & Weather Network
- **Pakistan FFC (18 stations, 1982–2025 daily):**
  - **3 Storage Reservoirs:** Tarbela, Chashma, Mangla
  - **15 River Barrages / Gauges:** Nowshera (Kabul River, D/S only), Kalabagh, Taunsa, Guddu, Sukkur, Kotri, Rasul, Marala, Qadirabad, Trimmu, Panjnad, Balloki, Sidhnai, Sulemanki, Islam
- **India CWC (3 upstream storage reservoirs, 2001–2022 daily):**
  - Gobind Sagar–Bhakra (Sutlej), Pong (Beas), Thein–Ranjit Sagar (Ravi)
- **Daily Meteorology (21 stations, NASA POWER):** Temperature (`T2M °C`), Relative Humidity (`RH2M %`), and Precipitation (`Rain mm/day`) — totaling **291,422 hydro rows** and **315,820 weather rows**.

### 2. Official PMD / FFD Flood Limits & Verified Basin Connectivity
- **Exact official PMD / FFD / NDMA discharge limits** (`Normal`, `Low`, `Medium`, `High`, `Very High`, `Exceptionally High` in cusecs) for all 18 Pakistan FFC stations, displayed right inside each station inspector card.
- **Indian reservoir monitoring** uses `wrislib.reservoir` for Gobind Sagar (Bhakra), Pong Dam and Thein Dam (Ranjit Sagar). The dashboard and map show the latest dated CWC weekly bulletin from the past 45 days, with storage in billion cubic metres (BCM), percent of live capacity and water level in metres. PMD flood counts cover Pakistan only. The 2001–2022 archive stays separate.
- **Reading freshness** is shown per dam. After one week readings are marked as older. If a refresh fails, the last available bulletin for that station is marked cached and expires outside the 45-day window.
- **Live Pakistan readings** combine PMD’s [river status feed](https://ffd.pmd.gov.pk/home/river-status) with the 18 station pages. Each station shows its own PKT reading time, available flows in cusecs, and reservoir level where reported. The daily table and the latest observation can differ on the same date.
- **Daily flow trends** show 7, 14 or 30 calendar days ending on the last published table date. The chart leaves missing dates blank and preserves reported zeroes. Daily changes compare consecutive calendar days. The PMD trend indicator comes from the current reading.
- **Verified PMD Flood Bulletin-B + India CWC topology:** Interactive river map (`/map`) and basin confluence schematic (`/network`) displaying strictly the **21 monitoring stations** connected by 20 hydrologically verified river routing edges and 4 confluence junctions (`Attock`, `Harike`, `Ahmadpur Sial`, `Mithankot`).

### 3. Real `Hanzla2005/HydroVision` Research Experiments (`/experiments`)
All metrics, charts, hyperparameters, and reports are parsed live from CSV/Markdown artifacts under `data/experiments/` with **zero hardcoded values**:
- **Experiment 1 — Reservoir Flow & Level Forecast (Phase 2):** 672 macro test/validation records across 21 stations, 4 configurations (`C1–C4`), 7 models (`LightGBM`, `XGBoost`, `LSTM`, `N-BEATS`, `Ridge Regression`, `Anomaly Persistence`, `Climatology`), 336 grid-search trials, 64 tuned ML/DL cells, and direct Phase 2 PDF report download (`/api/experiments/exp1/report.pdf`).
- **Experiment 2 — Daily Rainfall Forecast (Phase 1):** 1,200 station/config/horizon evaluations across all 21 stations (`Attention`, `GRU`, `LSTM`, `Seasonal average`, `Same as today`), showing deep learning beating both baselines in **213 / 240 cases**.
- **Experiment 3 — Satellite Reservoir Level Estimation (Phase 1):** 810 monthly Sentinel-1/2 records across all 6 storage reservoirs live-joined with month-end observed water levels (m) from SQLite, alongside validation-selected test metrics (`E3 ResNet-18 + Ridge`: MAE `2.626 m`, R² `0.749`).

---

## Application Pages

| Route | Page | Description |
|---|---|---|
| `/` | **Overview** | Live PMD FFD Pakistan telemetry + 1982–2025 historical date replay, 6-river summary, 21-station KPIs, interactive river map, and daily hydro + weather table & charts |
| `/map` | **River Map** | Fullscreen-safe interactive map (Live PMD FFD & Historical modes) with zoom-aware non-overlapping labels, rainfall overlay, station search, fly-to regions, and official PMD/FFD flood limits inspector |
| `/network` | **Flow & Weather** | Official PMD Bulletin-B + India CWC river schematic with upstream/downstream flow tracing and per-station historical hydro & weather charts |

---

## Project Structure

```text
.
├── backend/
│   ├── main.py                  # FastAPI entrypoint (lifespan historical DB check + CORS)
│   ├── config.py                # Local & Vercel Fluid Compute path settings
│   ├── basin_network.py         # 21 stations, official PMD/FFD flood limits & 20 river routing edges
│   ├── ffd_stations.py          # Station page parser and rolling CSV files
│   ├── live_wris.py             # CWC weekly storage and level readings via wrislib
│   ├── live_ffd.py              # Live PMD FFD telemetry fetcher (strictly mapped to 18 Pakistan stations)
│   ├── historical_store.py      # Excel -> SQLite ingestion & snapshot/timeseries/export queries
│   ├── experiments_service.py   # Live parser for Experiments 1, 2, and 3 artifacts
│   ├── model_lab.py             # Train-split causal backtesting & checkpoint loader service
│   ├── routers/                 # health, live, network, historical, experiments, models
│   ├── tests/test_api.py        # End-to-end FastAPI pytest suite (local & VERCEL=1 modes)
│   └── requirements.txt         # Minimal Python dependencies for Vercel & local runtime
├── frontend/
│   ├── src/
│   │   ├── pages/               # DashboardPage, LiveMapPage, RiverNetworkPage
│   │   ├── components/          # AppShell, FloodMap, BasinFlowDiagram, HistoricalDateBar, StationHistoryCharts, ui/
│   │   ├── context/             # Theme & backend health context
│   │   ├── services/api.ts      # Typed Axios API client
│   │   └── types/api.ts         # Strict TypeScript contracts
│   └── package.json
├── data/
│   ├── historical/              # Official Pakistan FFC 18-point, India CWC 3-dam, and 21 weather workbooks
│   └── experiments/             # Authentic Exp 1, Exp 2, and Exp 3 CSV/Markdown/PDF outputs
├── ml/attached_models/          # Optional drop-in directories for trained checkpoints
├── vercel.json                  # Vercel Services multi-service config (Vite frontend + FastAPI backend)
├── .env.example
└── start.sh
```

---

## PMD daily records

In Live Monitoring, select a station in Daily flow trends or click a row in Live Pakistan. Expand Daily readings for exact dates, flow values and any available level and storage measurements. The map’s Daily flow trends action opens the same station view. Archive Charts continues to use the historical workbooks.

The dashboard requests a quick summary while station pages load. The API caches the completed snapshot for five minutes. Refresh Live requests a fresh snapshot. Each full fetch writes the station facts to `ffd_live.csv` and merges the daily tables into `ffd_history.csv` by station and date. Both files are downloadable above the Live Pakistan table. The API includes up to 90 recent records per station and flags saved tables when the source is unavailable.

Files accumulate on demand under `FLOODLENS_STORAGE_DIR` (locally `backend/storage`). Vercel uses temporary per-instance storage. For continuous history beyond PMD’s rolling tables, use a persistent storage directory on a single server and run regular full fetches. The 1982–2025 archive is kept separate.

## Local Development

### Prerequisites
- Python 3.11+
- Node.js 18+

### 1. Environment Setup (Optional Google Maps Key)
```bash
cp .env.example .env
# Optional: set VITE_GOOGLE_MAPS_API_KEY in frontend/.env (falls back cleanly to Esri/OSM Leaflet without a key)
```

### 2. Backend (FastAPI)
On first startup, the backend automatically ingests the Excel workbooks in `data/historical/` into `backend/storage/historical_hydro.db`.
```bash
python3 -m venv backend/.venv
source backend/.venv/bin/activate
pip install -r backend/requirements.txt
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

### 3. Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev
```
Open **http://localhost:5173** (API docs at **http://localhost:8000/docs**).

### 4. Tests & Production Build
```bash
# Backend pytest suite
backend/.venv/bin/python -m pytest backend/tests/test_api.py -v

# Frontend lint, TypeScript check, and Vite build
npm run lint --prefix frontend
npm run build --prefix frontend
```

---

## Core API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Service status, station counts, hydro/weather row counts, and date coverage |
| `GET` | `/api/live/pakistan` | Combined live snapshot with 18 PMD stations and 3 CWC reservoirs including dated weekly records |
| `GET` | `/api/live/pakistan/export?dataset=live` | Download latest PMD station page observations |
| `GET` | `/api/live/pakistan/export?dataset=history` | Download accumulated PMD daily records |
| `GET` | `/api/network` | 21 stations, official PMD/FFD limits, and 20 river routing segments |
| `GET` | `/api/network/trace/{station_id}` | Full upstream contributors and downstream impact chain |
| `GET` | `/api/historical/summary` | Dataset spans, row totals, and notable historical flood dates |
| `GET` | `/api/historical/snapshot?date=YYYY-MM-DD` | 21-station daily hydrology, official PMD/FFD status, +24h observed status, and weather |
| `GET` | `/api/historical/station/{station_id}` | Multi-day hydrology + weather time series & all-time station statistics |
| `GET` | `/api/historical/export?date=YYYY-MM-DD&format=csv\|json` | Daily 21-station snapshot export |
| `GET` | `/api/experiments/overview` | Summary across all 3 HydroVision experiments |
| `GET` | `/api/experiments/exp1` | Experiment 1 macro metrics, config descriptions, and 64 tuned cells |
| `GET` | `/api/experiments/exp1/report.pdf` | Phase 2 Experiment Report PDF |
| `GET` | `/api/experiments/exp2` | Experiment 2 rainfall forecast metrics across all 21 stations |
| `GET` | `/api/experiments/exp3` | Experiment 3 satellite reservoir level test metrics + live SQLite-joined S1/S2 series |
