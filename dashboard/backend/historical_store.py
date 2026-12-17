"""Fast indexed SQLite store for 1982–2025 official 21-point reservoir, discharge, and weather Excel data.

Streams all Excel workbooks under data/historical/reservoir/ (Pakistan_FFC_18_Points.xlsx +
India_CWC_3_Reservoirs) and data/historical/weather/ (including Nowshera_Kabul.xlsx) using
stdlib zipfile + xml.etree.ElementTree and dynamically resolves column headers from Row 1.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import time
import xml.etree.ElementTree as ET
import zipfile
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from backend.basin_network import (
    BASIN_STATIONS,
    FLOOD_STATUS_META,
    FLOOD_STATUS_RANK,
    FLOW_SEGMENTS,
    STATION_BY_ID,
    classify_station_flood_status,
)
from backend.config import settings

logger = logging.getLogger("hydrovision.historical")

EXCEL_EPOCH = date(1899, 12, 30)
FT_TO_M = 0.3048
MAX_VALID_CUSECS = 5_000_000.0  # Matches HydroVision Phase 1/2 gross-error screen

NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}

PAK_SHEET_TO_ID: dict[str, str] = {
    "Tarbela": "tarbela",
    "Nowshera": "nowshera",
    "Kalabagh": "kalabagh",
    "Chashma": "chashma",
    "Taunsa": "taunsa",
    "Guddu": "guddu",
    "Sukkur": "sukkur",
    "Kotri": "kotri",
    "Mangla": "mangla",
    "Rasul": "rasul",
    "Marala": "marala",
    "Qadirabad": "qadirabad",
    "Trimmu": "trimmu",
    "Panjnad": "panjnad",
    "Balloki": "balloki",
    "Sidhnai": "sidhnai",
    "Sulemanki": "sulemanki",
    "Islam": "islam",
}

INDIA_SHEET_TO_ID: dict[str, str] = {
    "Gobind Sagar-Bhakra Reservoir": "gobind_sagar_bhakra",
    "Pong Reservoir": "pong",
    "Thein-Ranjit Sagar": "thein_ranjit_sagar",
}

WEATHER_SHEET_TO_ID: dict[str, str] = {
    "Tarbela_Dam": "tarbela",
    "Nowshera_Kabul": "nowshera",
    "POWER_Point_Daily_20000101_2026": "nowshera",
    "Kalabagh_Dam": "kalabagh",
    "Chashma_Barrage": "chashma",
    "Taunsa_Barrage": "taunsa",
    "Guddu_Barrage": "guddu",
    "Sukkur_Barrage": "sukkur",
    "Kotri_Barrage": "kotri",
    "Mangla_Dam": "mangla",
    "Rasul_Barrage": "rasul",
    "Marala_Headworks": "marala",
    "Qadirabad_Headworks": "qadirabad",
    "Trimmu_Headworks": "trimmu",
    "Panjnad_Headworks": "panjnad",
    "Balloki_Headworks": "balloki",
    "Sidhnai_Headworks": "sidhnai",
    "Sulemanki_Headworks": "sulemanki",
    "Islam_Barrage": "islam",
    "Gobind_Ranjit_Sagar_Dam": "gobind_sagar_bhakra",
    "Pong_Dam": "pong",
    "Thein_Ranjit_Sagar_Dam": "thein_ranjit_sagar",
}


def _parse_excel_date(raw: str | None) -> str | None:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        return s[:10]
    try:
        serial = int(float(s))
        if 20_000 <= serial <= 70_000:
            return (EXCEL_EPOCH + timedelta(days=serial)).isoformat()
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(s[:10], fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _parse_float(
    raw: str | None, *, nil_as_zero: bool = False, max_allowed: float | None = None
) -> float | None:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s or s in ("-", "--", "N/A", "NA", "nan", "NaN", "#REF!", "#VALUE!", "#N/A"):
        return None
    if s.lower() == "nil":
        return 0.0 if nil_as_zero else None
    try:
        val = float(s.replace(",", ""))
        if val <= -900.0 or val < 0:
            return None
        if max_allowed is not None and val >= max_allowed:
            return None
        return val
    except ValueError:
        return None


def _iter_xlsx_sheets(path: Path) -> Iterator[tuple[str, Iterator[dict[str, str]]]]:
    """Yield (sheet_name, row_dict_iterator) for every sheet in an .xlsx workbook."""
    with zipfile.ZipFile(path) as z:
        strings: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            t_tag = f"{{{NS['m']}}}t"
            for si in root.findall("m:si", NS):
                strings.append("".join(t.text or "" for t in si.iter(t_tag)))

        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        rel_map = {el.attrib["Id"]: el.attrib["Target"] for el in rels}

        row_tag = f"{{{NS['m']}}}row"
        c_tag = f"{{{NS['m']}}}c"
        v_tag = f"{{{NS['m']}}}v"
        is_tag = f"{{{NS['m']}}}is"
        t_tag = f"{{{NS['m']}}}t"
        rid_attr = f"{{{NS['r']}}}id"

        for sheet_el in wb.findall("m:sheets/m:sheet", NS):
            name = sheet_el.attrib["name"]
            target = rel_map[sheet_el.attrib[rid_attr]].lstrip("/")
            if not target.startswith("xl/"):
                target = "xl/" + target

            def _row_gen(sheet_target: str = target) -> Iterator[dict[str, str]]:
                with z.open(sheet_target) as fh:
                    for _, elem in ET.iterparse(fh, events=("end",)):
                        if elem.tag == row_tag:
                            cells: dict[str, str] = {}
                            for c in elem.findall(c_tag):
                                ref = c.attrib.get("r", "")
                                col = "".join(ch for ch in ref if ch.isalpha())
                                if not col:
                                    continue
                                ctype = c.attrib.get("t")
                                v_el = c.find(v_tag)
                                if v_el is not None and v_el.text is not None:
                                    if ctype == "s":
                                        idx = int(v_el.text)
                                        cells[col] = strings[idx] if idx < len(strings) else ""
                                    else:
                                        cells[col] = v_el.text
                                else:
                                    is_el = c.find(is_tag)
                                    if is_el is not None:
                                        cells[col] = "".join(x.text or "" for x in is_el.iter(t_tag))
                            yield cells
                            elem.clear()

            yield name, _row_gen()


class HistoricalHydroStore:
    """Indexed SQLite repository for all 21 stations' historical hydrology + weather."""

    def __init__(self, db_path: Path | None = None, historical_dir: Path | None = None) -> None:
        bundled = settings.BUNDLED_HISTORICAL_DB_PATH
        self.read_only: bool = False
        if db_path is not None:
            self.db_path = db_path
        elif settings.IS_VERCEL and bundled.exists() and bundled.stat().st_size > 0:
            self.db_path = bundled
            self.read_only = True
        else:
            self.db_path = settings.STORAGE_DIR / "historical_hydro.db"
        self.historical_dir = historical_dir or settings.HISTORICAL_DATA_DIR
        if not self.read_only:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        if self.read_only:
            uri = f"file:{self.db_path.as_posix()}?mode=ro&immutable=1"
            conn = sqlite3.connect(uri, uri=True, timeout=30.0)
            conn.row_factory = sqlite3.Row
            try:
                yield conn
            finally:
                conn.close()
            return

        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=DELETE")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS hydro_daily (
                    station_id TEXT NOT NULL,
                    obs_date TEXT NOT NULL,
                    obs_time TEXT,
                    us_cusecs REAL,
                    ds_cusecs REAL,
                    level_ft REAL,
                    level_m REAL,
                    max_level_ft REAL,
                    max_level_m REAL,
                    source TEXT NOT NULL,
                    PRIMARY KEY (station_id, obs_date)
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_hydro_date ON hydro_daily(obs_date)")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS weather_daily (
                    station_id TEXT NOT NULL,
                    obs_date TEXT NOT NULL,
                    rh2m REAL,
                    t2m REAL,
                    rain_mm REAL,
                    PRIMARY KEY (station_id, obs_date)
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_weather_date ON weather_daily(obs_date)")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS ingestion_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )

    def _compute_source_fingerprint(self) -> str:
        files = sorted(self.historical_dir.rglob("*.xlsx"))
        sig = [
            f"{p.relative_to(self.historical_dir)}:{p.stat().st_size}:{int(p.stat().st_mtime)}"
            for p in files
            if not p.name.startswith("~$")
        ]
        # Include schema version tag so ingestion refreshes when dynamic header parser changes
        return json.dumps({"v": 2, "files": sig})

    def ensure_ingested(self, force: bool = False) -> dict[str, Any]:
        """Ingest all Excel workbooks if DB is empty or source files changed."""
        if self.read_only:
            with self._connect() as conn:
                hydro_cnt = int(conn.execute("SELECT COUNT(*) FROM hydro_daily").fetchone()[0])
                weather_cnt = int(conn.execute("SELECT COUNT(*) FROM weather_daily").fetchone()[0])
            return {
                "status": "bundled_readonly",
                "hydro_rows": hydro_cnt,
                "weather_rows": weather_cnt,
            }

        if not self.historical_dir.exists():
            logger.warning("Historical directory does not exist: %s", self.historical_dir)
            return {"status": "missing_dir"}

        fp = self._compute_source_fingerprint()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT value FROM ingestion_meta WHERE key = 'source_fingerprint'"
            ).fetchone()
            hydro_cnt = int(conn.execute("SELECT COUNT(*) FROM hydro_daily").fetchone()[0])
            weather_cnt = int(conn.execute("SELECT COUNT(*) FROM weather_daily").fetchone()[0])
            if not force and row and row["value"] == fp and hydro_cnt > 0 and weather_cnt > 0:
                return {
                    "status": "cached",
                    "hydro_rows": hydro_cnt,
                    "weather_rows": weather_cnt,
                }

        t0 = time.perf_counter()
        logger.info("Ingesting 21-station official reservoir & weather Excel workbooks into SQLite...")

        hydro_batch: list[tuple[Any, ...]] = []
        weather_batch: list[tuple[Any, ...]] = []

        # 1. Reservoir & River Discharge Workbooks
        res_dir = self.historical_dir / "reservoir"
        if res_dir.exists():
            for path in sorted(res_dir.glob("*.xlsx")):
                if path.name.startswith("~$"):
                    continue
                lname = path.name.lower()
                if "pakistan" in lname or "ffc" in lname:
                    for sheet_name, rows in _iter_xlsx_sheets(path):
                        station_id = PAK_SHEET_TO_ID.get(sheet_name.strip())
                        if not station_id:
                            continue
                        st = STATION_BY_ID[station_id]
                        max_ft = st.max_level_ft
                        max_m = st.max_level_m

                        # Dynamic header detection (critical for Nowshera where Col C is D/S, not U/S!)
                        col_date, col_time, col_us, col_ds, col_lvl = "A", "B", "C", "D", "E"

                        for r_idx, cells in enumerate(rows):
                            if r_idx == 0:
                                col_us_found: str | None = None
                                col_ds_found: str | None = None
                                col_lvl_found: str | None = None
                                for col_letter, raw_hdr in cells.items():
                                    h = raw_hdr.strip().lower()
                                    if h == "date":
                                        col_date = col_letter
                                    elif h == "time":
                                        col_time = col_letter
                                    elif "u/s" in h or "upstream" in h:
                                        col_us_found = col_letter
                                    elif "d/s" in h or "downstream" in h:
                                        col_ds_found = col_letter
                                    elif "level" in h and "max" not in h:
                                        col_lvl_found = col_letter
                                col_us = col_us_found or ""
                                col_ds = col_ds_found or ""
                                col_lvl = col_lvl_found or ""
                                continue

                            if r_idx == 1 and "H" in cells and max_ft is None:
                                parsed_max = _parse_float(cells.get("H"))
                                if parsed_max:
                                    max_ft = parsed_max
                                    max_m = round(parsed_max * FT_TO_M, 3)

                            obs_date = _parse_excel_date(cells.get(col_date))
                            if not obs_date:
                                continue
                            obs_time = (cells.get(col_time) or "").strip() or None
                            us = (
                                _parse_float(
                                    cells.get(col_us),
                                    nil_as_zero=True,
                                    max_allowed=MAX_VALID_CUSECS,
                                )
                                if col_us
                                else None
                            )
                            ds = (
                                _parse_float(
                                    cells.get(col_ds),
                                    nil_as_zero=True,
                                    max_allowed=MAX_VALID_CUSECS,
                                )
                                if col_ds
                                else None
                            )
                            lvl_ft = (
                                _parse_float(cells.get(col_lvl))
                                if (col_lvl and st.category == "storage")
                                else None
                            )
                            lvl_m = round(lvl_ft * FT_TO_M, 3) if lvl_ft is not None else None
                            if us is None and ds is None and lvl_ft is None:
                                continue
                            hydro_batch.append(
                                (
                                    station_id,
                                    obs_date,
                                    obs_time,
                                    us,
                                    ds,
                                    lvl_ft,
                                    lvl_m,
                                    max_ft if st.category == "storage" else None,
                                    max_m if st.category == "storage" else None,
                                    "FFC (Pakistan)",
                                )
                            )
                elif "india" in lname or "cwc" in lname:
                    for sheet_name, rows in _iter_xlsx_sheets(path):
                        station_id = INDIA_SHEET_TO_ID.get(sheet_name.strip())
                        if not station_id:
                            continue
                        st = STATION_BY_ID[station_id]
                        for r_idx, cells in enumerate(rows):
                            if r_idx == 0:
                                continue
                            obs_date = _parse_excel_date(cells.get("A"))
                            if not obs_date:
                                continue
                            lvl_m = _parse_float(cells.get("B"))
                            frl_m = _parse_float(cells.get("C")) or st.max_level_m
                            if lvl_m is None:
                                continue
                            lvl_ft = round(lvl_m / FT_TO_M, 2)
                            frl_ft = round(frl_m / FT_TO_M, 2) if frl_m is not None else st.max_level_ft
                            hydro_batch.append(
                                (
                                    station_id,
                                    obs_date,
                                    None,
                                    None,
                                    None,
                                    lvl_ft,
                                    round(lvl_m, 3),
                                    frl_ft,
                                    round(frl_m, 3) if frl_m is not None else None,
                                    "CWC (India)",
                                )
                            )

        # 2. Daily Meteorological Workbooks (Dynamic column header resolution for T2M, RH2M, Rain)
        weather_dir = self.historical_dir / "weather"
        if weather_dir.exists():
            for path in sorted(weather_dir.glob("*.xlsx")):
                if path.name.startswith("~$"):
                    continue
                for sheet_name, rows in _iter_xlsx_sheets(path):
                    station_id = WEATHER_SHEET_TO_ID.get(sheet_name.strip())
                    if not station_id and "nowshera" in path.name.lower():
                        station_id = "nowshera"
                    if not station_id:
                        continue

                    col_date, col_rh, col_t2m, col_rain = "A", "B", "C", "D"
                    for r_idx, cells in enumerate(rows):
                        if r_idx == 0:
                            for col_letter, raw_hdr in cells.items():
                                h = raw_hdr.strip().lower()
                                if h == "date":
                                    col_date = col_letter
                                elif "rh" in h or "humid" in h:
                                    col_rh = col_letter
                                elif "t2m" in h or "temp" in h:
                                    col_t2m = col_letter
                                elif "rain" in h or "prec" in h:
                                    col_rain = col_letter
                            continue

                        obs_date = _parse_excel_date(cells.get(col_date))
                        if not obs_date:
                            continue
                        rh2m = _parse_float(cells.get(col_rh))
                        t2m = _parse_float(cells.get(col_t2m))
                        rain = _parse_float(cells.get(col_rain))
                        if rh2m is None and t2m is None and rain is None:
                            continue
                        weather_batch.append(
                            (
                                station_id,
                                obs_date,
                                round(rh2m, 2) if rh2m is not None else None,
                                round(t2m, 2) if t2m is not None else None,
                                round(max(rain, 0.0), 2) if rain is not None else None,
                            )
                        )

        with self._connect() as conn:
            conn.execute("DELETE FROM hydro_daily")
            conn.execute("DELETE FROM weather_daily")
            conn.executemany(
                """
                INSERT OR REPLACE INTO hydro_daily (
                    station_id, obs_date, obs_time, us_cusecs, ds_cusecs,
                    level_ft, level_m, max_level_ft, max_level_m, source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                hydro_batch,
            )
            conn.executemany(
                """
                INSERT OR REPLACE INTO weather_daily (
                    station_id, obs_date, rh2m, t2m, rain_mm
                ) VALUES (?, ?, ?, ?, ?)
                """,
                weather_batch,
            )
            conn.execute(
                "INSERT OR REPLACE INTO ingestion_meta (key, value) VALUES ('source_fingerprint', ?)",
                (fp,),
            )
            conn.execute(
                "INSERT OR REPLACE INTO ingestion_meta (key, value) VALUES ('ingested_at', ?)",
                (datetime.now(timezone.utc).isoformat(),),
            )

        elapsed = round(time.perf_counter() - t0, 2)
        logger.info(
            "Ingested %d hydro rows + %d weather rows in %.2fs",
            len(hydro_batch),
            len(weather_batch),
            elapsed,
        )
        return {
            "status": "ingested",
            "hydro_rows": len(hydro_batch),
            "weather_rows": len(weather_batch),
            "elapsed_seconds": elapsed,
        }

    def get_summary(self) -> dict[str, Any]:
        with self._connect() as conn:
            h_stat = conn.execute(
                "SELECT COUNT(*) AS cnt, COUNT(DISTINCT station_id) AS st_cnt, MIN(obs_date) AS min_d, MAX(obs_date) AS max_d FROM hydro_daily"
            ).fetchone()
            w_stat = conn.execute(
                "SELECT COUNT(*) AS cnt, COUNT(DISTINCT station_id) AS st_cnt, MIN(obs_date) AS min_d, MAX(obs_date) AS max_d FROM weather_daily"
            ).fetchone()
            pak_stat = conn.execute(
                "SELECT COUNT(DISTINCT station_id) AS st_cnt, MIN(obs_date) AS min_d, MAX(obs_date) AS max_d, COUNT(*) AS cnt FROM hydro_daily WHERE source = 'FFC (Pakistan)'"
            ).fetchone()
            ind_stat = conn.execute(
                "SELECT COUNT(DISTINCT station_id) AS st_cnt, MIN(obs_date) AS min_d, MAX(obs_date) AS max_d, COUNT(*) AS cnt FROM hydro_daily WHERE source = 'CWC (India)'"
            ).fetchone()

            notable_queries = [
                ("2010 Indus Super Flood", "2010-07-28", "2010-08-15"),
                ("2022 Monsoon Flood (Taunsa)", "2022-08-25", "2022-09-02"),
                ("2022 Lower Indus Peak (Kotri)", "2022-09-06", "2022-09-14"),
                ("2014 Jhelum–Chenab Flood", "2014-09-01", "2014-09-15"),
                ("1992 Jhelum–Indus Flood", "1992-09-05", "1992-09-20"),
                ("2025 Monsoon Peak", "2025-07-01", "2025-09-30"),
            ]
            notable_events: list[dict[str, Any]] = []
            for label, start_d, end_d in notable_queries:
                row = conn.execute(
                    """
                    SELECT obs_date, station_id, MAX(COALESCE(us_cusecs, 0), COALESCE(ds_cusecs, 0)) AS peak_q
                    FROM hydro_daily
                    WHERE obs_date BETWEEN ? AND ?
                      AND (us_cusecs IS NOT NULL OR ds_cusecs IS NOT NULL)
                      AND MAX(COALESCE(us_cusecs, 0), COALESCE(ds_cusecs, 0)) < 2000000
                    ORDER BY peak_q DESC
                    LIMIT 1
                    """,
                    (start_d, end_d),
                ).fetchone()
                if row and row["peak_q"] is not None:
                    st = STATION_BY_ID.get(row["station_id"])
                    notable_events.append(
                        {
                            "label": label,
                            "date": row["obs_date"],
                            "peak_station": st.name if st else row["station_id"],
                            "peak_cusecs": round(float(row["peak_q"]), 1),
                        }
                    )

            default_date = notable_events[0]["date"] if notable_events else (h_stat["max_d"] or "2010-08-09")

        return {
            "total_stations": int(h_stat["st_cnt"]) or len(BASIN_STATIONS),
            "pakistan_ffc": {
                "points": int(pak_stat["st_cnt"]),
                "min_date": pak_stat["min_d"],
                "max_date": pak_stat["max_d"],
                "rows": int(pak_stat["cnt"]),
                "source": "Federal Flood Commission (FFC), Pakistan",
            },
            "india_cwc": {
                "points": int(ind_stat["st_cnt"]),
                "min_date": ind_stat["min_d"],
                "max_date": ind_stat["max_d"],
                "rows": int(ind_stat["cnt"]),
                "source": "Central Water Commission (CWC), India",
            },
            "weather": {
                "points": int(w_stat["st_cnt"]),
                "min_date": w_stat["min_d"],
                "max_date": w_stat["max_d"],
                "rows": int(w_stat["cnt"]),
                "parameters": ["T2M (°C)", "RH2M (%)", "Rain (mm/day)"],
            },
            "min_date": h_stat["min_d"] or "1982-01-01",
            "max_date": h_stat["max_d"] or "2025-12-31",
            "default_date": default_date,
            "total_hydro_rows": int(h_stat["cnt"]),
            "total_weather_rows": int(w_stat["cnt"]),
            "notable_events": notable_events,
        }

    def get_snapshot(self, target_date: str) -> dict[str, Any]:
        """Return exact hydrology + next-24h status + weather for ALL 21 points on target_date."""
        dt = datetime.strptime(target_date, "%Y-%m-%d").date()
        next_date = (dt + timedelta(days=1)).isoformat()
        rain7_start = (dt - timedelta(days=6)).isoformat()

        with self._connect() as conn:
            hydro_today = {
                r["station_id"]: dict(r)
                for r in conn.execute(
                    "SELECT * FROM hydro_daily WHERE obs_date = ?", (target_date,)
                ).fetchall()
            }
            hydro_next = {
                r["station_id"]: dict(r)
                for r in conn.execute(
                    "SELECT * FROM hydro_daily WHERE obs_date = ?", (next_date,)
                ).fetchall()
            }
            weather_today = {
                r["station_id"]: dict(r)
                for r in conn.execute(
                    "SELECT * FROM weather_daily WHERE obs_date = ?", (target_date,)
                ).fetchall()
            }
            rain_7d_map = {
                r["station_id"]: round(float(r["rain_sum"]), 2)
                for r in conn.execute(
                    """
                    SELECT station_id, SUM(COALESCE(rain_mm, 0)) AS rain_sum
                    FROM weather_daily
                    WHERE obs_date BETWEEN ? AND ?
                    GROUP BY station_id
                    """,
                    (rain7_start, target_date),
                ).fetchall()
            }

        stations_out: list[dict[str, Any]] = []
        status_counts: dict[str, int] = {k: 0 for k in FLOOD_STATUS_META}
        peak_station: dict[str, Any] | None = None
        wettest_station: dict[str, Any] | None = None
        wettest_7d_station: dict[str, Any] | None = None
        warmest_station: dict[str, Any] | None = None
        coolest_station: dict[str, Any] | None = None
        temps: list[float] = []
        humidities: list[float] = []
        rains: list[float] = []
        rains_7d: list[float] = []
        flooded_count = 0
        active_hydro_count = 0
        reservoirs_high = 0
        station_status_lookup: dict[str, tuple[str, str]] = {}

        for st in BASIN_STATIONS:
            h = hydro_today.get(st.id)
            hn = hydro_next.get(st.id)
            w = weather_today.get(st.id)

            us = h["us_cusecs"] if h else None
            ds = h["ds_cusecs"] if h else None
            lvl_ft = h["level_ft"] if h else None
            lvl_m = h["level_m"] if h else None
            max_ft = h["max_level_ft"] if h and h["max_level_ft"] else st.max_level_ft
            max_m = h["max_level_m"] if h and h["max_level_m"] else st.max_level_m
            obs_time = h["obs_time"] if h else None

            if h is not None:
                active_hydro_count += 1

            status_key, status_color = classify_station_flood_status(st, us, ds, lvl_m, max_m)
            station_status_lookup[st.id] = (status_key, status_color)
            status_counts[status_key] = status_counts.get(status_key, 0) + 1
            if FLOOD_STATUS_RANK.get(status_key, -1) >= 1:
                flooded_count += 1

            next_status_key, next_status_color = classify_station_flood_status(
                st,
                hn["us_cusecs"] if hn else None,
                hn["ds_cusecs"] if hn else None,
                hn["level_m"] if hn else None,
                hn["max_level_m"] if hn and hn["max_level_m"] else st.max_level_m,
            )

            peak_q = max([v for v in (us, ds) if v is not None], default=None)
            if peak_q is not None and peak_q < 2_000_000:
                if peak_station is None or peak_q > peak_station["cusecs"]:
                    peak_station = {
                        "id": st.id,
                        "name": st.name,
                        "river": st.river,
                        "cusecs": round(peak_q, 1),
                        "status": status_key,
                    }

            fill_pct = None
            level_margin_m = None
            if st.category == "storage" and lvl_m is not None and max_m is not None and max_m > 0:
                fill_pct = round(min(100.0, (lvl_m / max_m) * 100.0), 1)
                level_margin_m = round(max_m - lvl_m, 2)
                if level_margin_m <= 5.0:
                    reservoirs_high += 1

            rain_mm = w["rain_mm"] if w else None
            t2m = w["t2m"] if w else None
            rh2m = w["rh2m"] if w else None
            rain_7d = rain_7d_map.get(st.id)

            if t2m is not None:
                temps.append(t2m)
                if warmest_station is None or t2m > warmest_station["t2m_c"]:
                    warmest_station = {"id": st.id, "name": st.name, "river": st.river, "t2m_c": round(t2m, 1)}
                if coolest_station is None or t2m < coolest_station["t2m_c"]:
                    coolest_station = {"id": st.id, "name": st.name, "river": st.river, "t2m_c": round(t2m, 1)}
            if rh2m is not None:
                humidities.append(rh2m)
            if rain_mm is not None:
                rains.append(rain_mm)
                if wettest_station is None or rain_mm > wettest_station["rain_mm"]:
                    wettest_station = {
                        "id": st.id,
                        "name": st.name,
                        "river": st.river,
                        "rain_mm": round(rain_mm, 2),
                        "rain_7d_mm": rain_7d,
                    }
            if rain_7d is not None:
                rains_7d.append(rain_7d)
                if wettest_7d_station is None or rain_7d > wettest_7d_station["rain_7d_mm"]:
                    wettest_7d_station = {
                        "id": st.id,
                        "name": st.name,
                        "river": st.river,
                        "rain_mm": round(rain_mm, 2) if rain_mm is not None else None,
                        "rain_7d_mm": round(rain_7d, 2),
                    }

            if peak_q is not None:
                map_badge_text = f"{int(round(peak_q)):,}"
            elif lvl_m is not None:
                map_badge_text = f"{lvl_m:.1f}m"
            else:
                map_badge_text = "—"

            stations_out.append(
                {
                    "num": st.num,
                    "id": st.id,
                    "name": st.name,
                    "country": st.country,
                    "river": st.river,
                    "category": st.category,
                    "lat": st.lat,
                    "lon": st.lon,
                    "source_agency": st.source_agency,
                    "obs_time": obs_time,
                    "us_cusecs": round(us, 1) if us is not None else None,
                    "ds_cusecs": round(ds, 1) if ds is not None else None,
                    "peak_cusecs": round(peak_q, 1) if peak_q is not None else None,
                    "level_ft": round(lvl_ft, 2) if lvl_ft is not None else None,
                    "level_m": round(lvl_m, 2) if lvl_m is not None else None,
                    "max_level_ft": max_ft if st.category == "storage" else None,
                    "max_level_m": max_m if st.category == "storage" else None,
                    "fill_pct": fill_pct,
                    "level_margin_m": level_margin_m,
                    "flood_status": status_key,
                    "flood_status_color": status_color,
                    "next_24h_status": next_status_key,
                    "next_24h_color": next_status_color,
                    "map_badge_text": map_badge_text,
                    "weather": {
                        "rain_mm": rain_mm,
                        "rain_7d_mm": rain_7d,
                        "t2m_c": t2m,
                        "rh2m_pct": rh2m,
                    },
                }
            )

        segment_statuses: dict[str, dict[str, str]] = {}
        for seg in FLOW_SEGMENTS:
            s_from = station_status_lookup.get(seg["from_id"], ("No Data", "#64748b"))
            s_to = station_status_lookup.get(seg["to_id"], ("No Data", "#64748b"))
            chosen = (
                s_from
                if FLOOD_STATUS_RANK.get(s_from[0], -2) >= FLOOD_STATUS_RANK.get(s_to[0], -2)
                else s_to
            )
            segment_statuses[seg["id"]] = {
                "status": chosen[0],
                "color": chosen[1] if chosen[0] != "No Data" else "#38bdf8",
            }

        return {
            "date": target_date,
            "next_date": next_date,
            "weather_source": "NASA POWER Historical Archive (21-Station Excel)",
            "summary": {
                "active_hydro_stations": active_hydro_count,
                "active_weather_stations": len(temps),
                "total_stations": len(BASIN_STATIONS),
                "stations_in_flood": flooded_count,
                "reservoirs_near_max": reservoirs_high,
                "peak_discharge": peak_station,
                "wettest_station": wettest_station,
                "wettest_7d_station": wettest_7d_station,
                "warmest_station": warmest_station,
                "coolest_station": coolest_station,
                "basin_avg_temp_c": round(sum(temps) / len(temps), 1) if temps else None,
                "basin_avg_rh2m_pct": round(sum(humidities) / len(humidities), 1) if humidities else None,
                "basin_avg_rain_mm": round(sum(rains) / len(rains), 2) if rains else None,
                "basin_avg_rain_7d_mm": round(sum(rains_7d) / len(rains_7d), 2) if rains_7d else None,
                "status_counts": status_counts,
            },
            "segment_statuses": segment_statuses,
            "stations": stations_out,
        }

    def get_station_timeseries(
        self,
        station_id: str,
        *,
        center_date: str | None = None,
        window_days: int = 30,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> dict[str, Any]:
        if station_id not in STATION_BY_ID:
            raise KeyError(f"Unknown station '{station_id}'")

        st = STATION_BY_ID[station_id]

        with self._connect() as conn:
            span_row = conn.execute(
                """
                SELECT MIN(obs_date) AS min_d, MAX(obs_date) AS max_d
                FROM hydro_daily
                WHERE station_id = ?
                """,
                (station_id,),
            ).fetchone()
            w_span_row = conn.execute(
                """
                SELECT MIN(obs_date) AS min_d, MAX(obs_date) AS max_d
                FROM weather_daily
                WHERE station_id = ?
                """,
                (station_id,),
            ).fetchone()

            if start_date and end_date:
                s_date, e_date = start_date, end_date
                effective_center = center_date or s_date
            else:
                req_date = center_date or "2010-08-09"
                # Clamp requested center_date if it falls completely outside station archive coverage
                min_avail = min(
                    [d for d in (span_row["min_d"], w_span_row["min_d"]) if d],
                    default="1982-01-01",
                )
                max_avail = max(
                    [d for d in (span_row["max_d"], w_span_row["max_d"]) if d],
                    default="2025-12-31",
                )
                # Prefer hydro max date when requested date exceeds both hydro & weather (e.g., live 2026 date)
                if req_date > max_avail:
                    effective_center = span_row["max_d"] or max_avail
                elif req_date < min_avail:
                    effective_center = span_row["min_d"] or min_avail
                else:
                    effective_center = req_date
                ref = datetime.strptime(effective_center, "%Y-%m-%d").date()
                half = max(7, min(window_days // 2, 185))
                s_date = (ref - timedelta(days=half)).isoformat()
                e_date = (ref + timedelta(days=half)).isoformat()

            hydro_rows = {
                r["obs_date"]: dict(r)
                for r in conn.execute(
                    """
                    SELECT * FROM hydro_daily
                    WHERE station_id = ? AND obs_date BETWEEN ? AND ?
                    ORDER BY obs_date ASC
                    """,
                    (station_id, s_date, e_date),
                ).fetchall()
            }
            weather_rows = {
                r["obs_date"]: dict(r)
                for r in conn.execute(
                    """
                    SELECT * FROM weather_daily
                    WHERE station_id = ? AND obs_date BETWEEN ? AND ?
                    ORDER BY obs_date ASC
                    """,
                    (station_id, s_date, e_date),
                ).fetchall()
            }

            ext = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_days,
                    MIN(obs_date) AS first_date,
                    MAX(obs_date) AS last_date,
                    MAX(CASE WHEN MAX(COALESCE(us_cusecs, 0), COALESCE(ds_cusecs, 0)) < 2000000
                        THEN MAX(COALESCE(us_cusecs, 0), COALESCE(ds_cusecs, 0)) END) AS max_q,
                    AVG(CASE WHEN COALESCE(ds_cusecs, us_cusecs) < 2000000
                        THEN COALESCE(ds_cusecs, us_cusecs) END) AS avg_q,
                    MIN(level_m) AS min_lvl_m,
                    MAX(level_m) AS max_lvl_m,
                    MIN(level_ft) AS min_lvl_ft,
                    MAX(level_ft) AS max_lvl_ft
                FROM hydro_daily
                WHERE station_id = ?
                """,
                (station_id,),
            ).fetchone()

            peak_row = conn.execute(
                """
                SELECT obs_date, MAX(COALESCE(us_cusecs, 0), COALESCE(ds_cusecs, 0)) AS q
                FROM hydro_daily
                WHERE station_id = ?
                  AND (us_cusecs IS NOT NULL OR ds_cusecs IS NOT NULL)
                  AND MAX(COALESCE(us_cusecs, 0), COALESCE(ds_cusecs, 0)) < 2000000
                ORDER BY q DESC
                LIMIT 1
                """,
                (station_id,),
            ).fetchone()

            w_ext = conn.execute(
                """
                SELECT
                    MAX(rain_mm) AS max_rain,
                    AVG(t2m) AS avg_temp,
                    AVG(rh2m) AS avg_rh
                FROM weather_daily
                WHERE station_id = ?
                """,
                (station_id,),
            ).fetchone()

        all_dates = sorted(set(hydro_rows.keys()) | set(weather_rows.keys()))
        series: list[dict[str, Any]] = []
        for d in all_dates:
            h = hydro_rows.get(d)
            w = weather_rows.get(d)
            us = h["us_cusecs"] if h else None
            ds = h["ds_cusecs"] if h else None
            lvl_ft = h["level_ft"] if h else None
            lvl_m = h["level_m"] if h else None
            max_m = h["max_level_m"] if h and h["max_level_m"] else st.max_level_m
            status_key, status_color = classify_station_flood_status(st, us, ds, lvl_m, max_m)
            series.append(
                {
                    "date": d,
                    "us_cusecs": round(us, 1) if us is not None else None,
                    "ds_cusecs": round(ds, 1) if ds is not None else None,
                    "level_ft": round(lvl_ft, 2) if lvl_ft is not None else None,
                    "level_m": round(lvl_m, 2) if lvl_m is not None else None,
                    "flood_status": status_key,
                    "flood_status_color": status_color,
                    "rain_mm": w["rain_mm"] if w else None,
                    "t2m_c": w["t2m"] if w else None,
                    "rh2m_pct": w["rh2m"] if w else None,
                }
            )

        return {
            "station": {
                "num": st.num,
                "id": st.id,
                "name": st.name,
                "country": st.country,
                "river": st.river,
                "category": st.category,
                "lat": st.lat,
                "lon": st.lon,
                "source_agency": st.source_agency,
                "max_level_ft": st.max_level_ft,
                "max_level_m": st.max_level_m,
                "flood_thresholds": (
                    {
                        "low": st.thresholds.low,
                        "medium": st.thresholds.medium,
                        "high": st.thresholds.high,
                        "very_high": st.thresholds.very_high,
                        "exceptionally_high": st.thresholds.exceptionally_high,
                    }
                    if st.thresholds
                    else None
                ),
            },
            "start_date": s_date,
            "end_date": e_date,
            "effective_center_date": effective_center,
            "records_count": len(series),
            "all_time_stats": {
                "total_days": int(ext["total_days"]),
                "first_date": ext["first_date"],
                "last_date": ext["last_date"],
                "max_discharge_cusecs": round(float(ext["max_q"]), 1) if ext["max_q"] is not None else None,
                "avg_discharge_cusecs": round(float(ext["avg_q"]), 1) if ext["avg_q"] is not None else None,
                "peak_discharge_date": peak_row["obs_date"] if peak_row else None,
                "min_level_m": round(float(ext["min_lvl_m"]), 2) if ext["min_lvl_m"] is not None else None,
                "max_level_m": round(float(ext["max_lvl_m"]), 2) if ext["max_lvl_m"] is not None else None,
                "min_level_ft": round(float(ext["min_lvl_ft"]), 2) if ext["min_lvl_ft"] is not None else None,
                "max_level_ft": round(float(ext["max_lvl_ft"]), 2) if ext["max_lvl_ft"] is not None else None,
                "max_daily_rain_mm": round(float(w_ext["max_rain"]), 2) if w_ext and w_ext["max_rain"] is not None else None,
                "avg_temp_c": round(float(w_ext["avg_temp"]), 1) if w_ext and w_ext["avg_temp"] is not None else None,
                "avg_humidity_pct": round(float(w_ext["avg_rh"]), 1) if w_ext and w_ext["avg_rh"] is not None else None,
            },
            "series": series,
        }

    def get_station_peaks(self) -> dict[str, Any]:
        """All-time peak discharge, reservoir level ranges, and max daily rainfall across all 21 points."""
        with self._connect() as conn:
            h_rows = {
                r["station_id"]: dict(r)
                for r in conn.execute(
                    """
                    SELECT
                        station_id,
                        COUNT(*) AS days,
                        MAX(CASE WHEN MAX(COALESCE(us_cusecs, 0), COALESCE(ds_cusecs, 0)) < 2000000
                            THEN MAX(COALESCE(us_cusecs, 0), COALESCE(ds_cusecs, 0)) END) AS peak_cusecs,
                        AVG(CASE WHEN COALESCE(ds_cusecs, us_cusecs) < 2000000
                            THEN COALESCE(ds_cusecs, us_cusecs) END) AS avg_cusecs,
                        MIN(level_m) AS min_level_m,
                        MAX(level_m) AS max_level_m
                    FROM hydro_daily
                    GROUP BY station_id
                    """
                ).fetchall()
            }
            w_rows = {
                r["station_id"]: dict(r)
                for r in conn.execute(
                    """
                    SELECT
                        station_id,
                        MAX(rain_mm) AS max_rain_mm,
                        AVG(rain_mm) AS avg_rain_mm,
                        AVG(t2m) AS avg_t2m_c,
                        AVG(rh2m) AS avg_rh2m_pct
                    FROM weather_daily
                    GROUP BY station_id
                    """
                ).fetchall()
            }

        items = []
        for st in BASIN_STATIONS:
            hr = h_rows.get(st.id)
            wr = w_rows.get(st.id)
            items.append(
                {
                    "num": st.num,
                    "id": st.id,
                    "name": st.name,
                    "country": st.country,
                    "river": st.river,
                    "category": st.category,
                    "days_recorded": int(hr["days"]) if hr else 0,
                    "peak_cusecs": round(float(hr["peak_cusecs"]), 1) if hr and hr["peak_cusecs"] is not None else None,
                    "avg_cusecs": round(float(hr["avg_cusecs"]), 1) if hr and hr["avg_cusecs"] is not None else None,
                    "min_level_m": round(float(hr["min_level_m"]), 2) if hr and hr["min_level_m"] is not None else None,
                    "max_level_m": round(float(hr["max_level_m"]), 2) if hr and hr["max_level_m"] is not None else None,
                    "max_rain_mm": round(float(wr["max_rain_mm"]), 2) if wr and wr["max_rain_mm"] is not None else None,
                    "avg_rain_mm": round(float(wr["avg_rain_mm"]), 2) if wr and wr["avg_rain_mm"] is not None else None,
                    "avg_t2m_c": round(float(wr["avg_t2m_c"]), 1) if wr and wr["avg_t2m_c"] is not None else None,
                    "avg_rh2m_pct": round(float(wr["avg_rh2m_pct"]), 1) if wr and wr["avg_rh2m_pct"] is not None else None,
                }
            )
        return {"stations": items}

    def get_station_hydro_series_raw(self, station_id: str, column: str) -> list[tuple[str, float]]:
        """Return ordered (obs_date, value) pairs for a station parameter (for real-time model testing)."""
        allowed = {"us_cusecs", "ds_cusecs", "level_m"}
        if column not in allowed:
            raise ValueError(f"Unsupported hydro column '{column}'")
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT obs_date, {column} AS val
                FROM hydro_daily
                WHERE station_id = ? AND {column} IS NOT NULL
                ORDER BY obs_date ASC
                """,
                (station_id,),
            ).fetchall()
        return [(r["obs_date"], float(r["val"])) for r in rows]

    def get_station_weather_series_raw(self, station_id: str) -> list[dict[str, Any]]:
        """Return ordered weather rows for a station (for real-time weather model testing)."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT obs_date, t2m, rh2m, rain_mm
                FROM weather_daily
                WHERE station_id = ? AND rain_mm IS NOT NULL
                ORDER BY obs_date ASC
                """,
                (station_id,),
            ).fetchall()
        return [
            {
                "date": r["obs_date"],
                "t2m": float(r["t2m"]) if r["t2m"] is not None else None,
                "rh2m": float(r["rh2m"]) if r["rh2m"] is not None else None,
                "rain_mm": float(r["rain_mm"]),
            }
            for r in rows
        ]

    def get_month_end_levels_m(self, station_id: str) -> dict[str, float]:
        """Return { 'YYYY-MM': last_observed_level_m } for matching Experiment 3 satellite composites."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT substr(obs_date, 1, 7) AS ym, obs_date, level_m
                FROM hydro_daily
                WHERE station_id = ? AND level_m IS NOT NULL
                ORDER BY obs_date ASC
                """,
                (station_id,),
            ).fetchall()
        out: dict[str, float] = {}
        for r in rows:
            out[r["ym"]] = float(r["level_m"])
        return out


historical_store = HistoricalHydroStore()
