# HydroVision
Multimodal AI for Transboundary River flow forecasting and water resource management in the 
Indus Basin

## Web Dashboard (`dashboard/`)

- **Live Deployment:** https://floodlens-ai-olive.vercel.app
- **Source Code:** [`./dashboard/`](./dashboard/) (React + TypeScript + FastAPI + SQLite + Leaflet/Google Maps)
- **Standalone Web Mirror:** https://github.com/Hanzla2005/HydroVision-Web

Includes live Pakistan PMD FFD river discharge & reservoir monitoring (18 stations), live 21-station Open-Meteo meteorology, historical daily archive replay (1982–2025 for Pakistan FFC, 2001–2022 for India CWC), and an interactive Indus Basin river connectivity flow diagram. See [`dashboard/README.md`](./dashboard/README.md) for local setup and API endpoints.

## India reservoir dataset

The [daily dataset](dataset/reservoir/India_3_Reservoirs_Final_2001_2025.csv) covers Bhakra, Pong and Thein from 2001 through 2025. See the [column guide and validation rules](dataset/reservoir/README.md#india-daily-reservoir-levels) before using reconstructed levels. The dashboard replay uses a separate historical archive.
