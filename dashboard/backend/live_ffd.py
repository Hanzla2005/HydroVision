"""Live Pakistan River Discharge & Reservoir Level Service (PMD Flood Forecasting Division).

Combines PMD FFD station pages and rolling daily tables with the official river-status feed.

Strictly limited to our 21 monitoring locations:
- 18 Pakistan FFC stations mapped directly to exact live PMD FFD values, statuses, trends, and dam levels.
- 3 Indian storage reservoirs with dated CWC weekly bulletins from wrislib.
- Zero external/unmonitored points included.
"""

from __future__ import annotations

import json
import logging
import ssl
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any

from backend.basin_network import (
    BASIN_STATIONS,
    FLOOD_STATUS_META,
    FLOOD_STATUS_RANK,
    FLOW_SEGMENTS,
)
from backend.config import settings
from backend.ffd_stations import FFD_SOURCE_URL, STATION_PATHS, fetch_station_pages, save_records
from backend.live_weather import live_weather_service
from backend.live_wris import get_india_readings

logger = logging.getLogger("hydrovision.live_ffd")

FFD_STATUS_ENDPOINT = "https://ffd.pmd.gov.pk/home/river-status"
CACHE_TTL_SECONDS = 300
FT_TO_M = 0.3048

# Exact mapping from PMD FFD station node names -> our 18 Pakistan FFC station IDs ONLY
FFD_NODE_TO_STATION_ID: dict[str, str] = {
    "Tarbela Dam": "tarbela",
    "Nowshera": "nowshera",
    "Kala Bagh": "kalabagh",
    "Chashma": "chashma",
    "Taunsa": "taunsa",
    "Guddu": "guddu",
    "Sukkur": "sukkur",
    "Kotri": "kotri",
    "Mangla Dam": "mangla",
    "New Rasul": "rasul",
    "Marala": "marala",
    "Qadirabad": "qadirabad",
    "Trimmu": "trimmu",
    "Panjnad": "panjnad",
    "Balloki": "balloki",
    "Sidhnai": "sidhnai",
    "Sulemanki": "sulemanki",
    "Islam": "islam",
}

FFD_STATUS_TO_KEY: dict[str, str] = {
    "normal": "Normal",
    "low": "Low Flood",
    "medium": "Medium Flood",
    "high": "High Flood",
    "very_high": "Very High Flood",
    "ex_high": "Exceptionally High",
}

TREND_LABELS: dict[str, str] = {
    "up": "Rising",
    "down": "Falling",
    "right": "Steady",
}

PAKISTAN_RIVERS_ORDER = ("Indus", "Kabul", "Jhelum", "Chenab", "Ravi", "Sutlej")


def _parse_number(raw: Any) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    s = str(raw).replace(",", "").strip()
    if not s or s.lower() in ("null", "none", "n/a", "-", "—"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _map_ffd_status(raw_status: str | None) -> tuple[str, str]:
    key = FFD_STATUS_TO_KEY.get((raw_status or "").strip().lower())
    if key and key in FLOOD_STATUS_META:
        return key, FLOOD_STATUS_META[key]["color"]
    return "No Data", FLOOD_STATUS_META["No Data"]["color"]


def _reading_is_newer(candidate: str | None, current: str, reference: str) -> bool:
    if not candidate:
        return False
    # PMD omits the year. Interpret both timestamps near the feed date, including New Year.
    anchor = datetime.fromisoformat(reference)

    def at(label: str) -> datetime:
        dates = []
        for year in range(anchor.year - 1, anchor.year + 2):
            try:
                fmt = "%Y %d-%b %H:%M PKT" if ":" in label else "%Y %d-%b %H PKT"
                dates.append(datetime.strptime(f"{year} {label}", fmt))
            except ValueError:
                continue
        return min(dates, key=lambda day: abs(day - anchor))

    try:
        return at(candidate) > at(current)
    except ValueError:
        return False


class LiveFFDService:
    """Fetches, caches, and normalizes live official PMD FFD readings for our 18 Pakistan stations."""

    def __init__(self, ttl_seconds: int = CACHE_TTL_SECONDS, storage_dir: Path = settings.STORAGE_DIR) -> None:
        self.ttl_seconds = ttl_seconds
        self.storage_dir = storage_dir
        self._lock = Lock()
        self._raw: dict[str, Any] | None = None
        self._raw_ts = 0.0
        self._cache_payload: dict[str, Any] | None = None
        self._cache_ts: float = 0.0

    def _fetch_raw_json(self) -> dict[str, Any]:
        req = urllib.request.Request(
            FFD_STATUS_ENDPOINT,
            headers={
                "Accept": "application/json",
                "User-Agent": "HydroVision/2.0 (Indus Basin Hydrological Research Platform)",
            },
        )
        ctx = ssl.create_default_context()
        with urllib.request.urlopen(req, timeout=12, context=ctx) as resp:
            if resp.status != 200:
                raise RuntimeError(f"PMD FFD returned HTTP {resp.status}")
            body = resp.read().decode("utf-8")
            return json.loads(body)

    def normalize_ffd_payload(
        self,
        raw: dict[str, Any],
        *,
        fetched_at_iso: str,
        cached: bool,
        weather_bundle: dict[str, Any] | None = None,
        pages: dict[str, dict[str, Any]] | None = None,
        india: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Transform raw PMD FFD JSON + optional live 21-station weather strictly for our 21 basin stations."""
        nodes: dict[str, dict[str, Any]] = raw.get("nodes") or {}
        station_nodes_by_id: dict[str, tuple[str, dict[str, Any]]] = {}
        for ffd_name, st_id in FFD_NODE_TO_STATION_ID.items():
            if ffd_name in nodes:
                station_nodes_by_id[st_id] = (ffd_name, nodes[ffd_name])

        weather_map: dict[str, dict[str, Any]] = (weather_bundle or {}).get("stations") or {}

        updated_pkt = str(raw.get("updated") or "See station times")
        updated_iso = str(raw.get("updated_iso") or "")
        date_only = updated_iso[:10] if len(updated_iso) >= 10 else datetime.now(timezone.utc).date().isoformat()

        stations_out: list[dict[str, Any]] = []
        status_counts: dict[str, int] = {k: 0 for k in FLOOD_STATUS_META}
        status_counts["No Record"] = 0
        station_status_lookup: dict[str, tuple[str, str]] = {}

        active_live_stations = 0
        active_indian_reservoirs = 0
        stations_in_flood = 0
        reservoirs_near_max = 0
        peak_discharge: dict[str, Any] | None = None
        wettest_station: dict[str, Any] | None = None
        wettest_7d_station: dict[str, Any] | None = None
        warmest_station: dict[str, Any] | None = None
        coolest_station: dict[str, Any] | None = None
        temps: list[float] = []
        humidities: list[float] = []
        rains: list[float] = []
        rains_7d: list[float] = []

        for st in BASIN_STATIONS:
            w = weather_map.get(st.id) or {}
            rain_mm = w.get("rain_mm")
            rain_7d_mm = w.get("rain_7d_mm")
            t2m_c = w.get("t2m_c")
            rh2m_pct = w.get("rh2m_pct")

            if t2m_c is not None:
                temps.append(float(t2m_c))
                if warmest_station is None or t2m_c > warmest_station["t2m_c"]:
                    warmest_station = {"id": st.id, "name": st.name, "river": st.river, "t2m_c": t2m_c}
                if coolest_station is None or t2m_c < coolest_station["t2m_c"]:
                    coolest_station = {"id": st.id, "name": st.name, "river": st.river, "t2m_c": t2m_c}
            if rh2m_pct is not None:
                humidities.append(float(rh2m_pct))
            if rain_mm is not None:
                rains.append(float(rain_mm))
                if wettest_station is None or rain_mm > wettest_station["rain_mm"]:
                    wettest_station = {
                        "id": st.id,
                        "name": st.name,
                        "river": st.river,
                        "rain_mm": round(float(rain_mm), 2),
                        "rain_7d_mm": round(float(rain_7d_mm), 2) if rain_7d_mm is not None else None,
                    }
            if rain_7d_mm is not None:
                rains_7d.append(float(rain_7d_mm))
                if wettest_7d_station is None or rain_7d_mm > wettest_7d_station["rain_7d_mm"]:
                    wettest_7d_station = {
                        "id": st.id,
                        "name": st.name,
                        "river": st.river,
                        "rain_mm": round(float(rain_mm), 2) if rain_mm is not None else None,
                        "rain_7d_mm": round(float(rain_7d_mm), 2),
                    }

            weather_payload = {
                "rain_mm": rain_mm,
                "rain_7d_mm": rain_7d_mm,
                "t2m_c": t2m_c,
                "rh2m_pct": rh2m_pct,
                "temp_max_c": w.get("temp_max_c"),
                "temp_min_c": w.get("temp_min_c"),
                "wind_kmh": w.get("wind_kmh"),
                "weather_code": w.get("weather_code"),
                "weather_label": w.get("weather_label"),
                "observed_at": w.get("observed_at"),
            }

            entry = station_nodes_by_id.get(st.id)
            page = (pages or {}).get(st.id, {})
            primary = page.get("primary")
            if entry or primary:
                ffd_name, node = entry or (st.name, {})
                # Never label a gauge's only inflow as downstream discharge.
                use_page = bool(primary)
                if use_page and node.get("time") and page.get("time") != node["time"]:
                    # The status feed and station pages can refresh at different times.
                    use_page = _reading_is_newer(page.get("time"), node["time"], date_only)
                if use_page:
                    same_time = node.get("time") == page.get("time")
                    node = {
                        **(node if same_time else {}),
                        **{k: page[k] for k in ("time", "status", "trend", "level") if page.get(k) is not None},
                    }
                    q_val = page[primary]
                    inflow = page.get("inflow")
                    downstream = page.get("outflow")
                else:
                    raw_q = _parse_number(node.get("discharge"))
                    # Only a station fact confirms an explicit zero in the summary feed.
                    q_val = raw_q if raw_q is not None and raw_q > 0 else None
                    inflow = None
                    downstream = q_val
                lvl_ft = _parse_number(node.get("level"))
                lvl_m = round(lvl_ft * FT_TO_M, 2) if lvl_ft is not None else None
                has_live_record = q_val is not None or lvl_ft is not None

                if has_live_record:
                    active_live_stations += 1
                    status_key, status_color = _map_ffd_status(node.get("status"))
                    trend_code = node.get("trend")
                    trend_label: str | None = TREND_LABELS.get(trend_code)
                    obs_time = str(node.get("time") or updated_pkt)
                else:
                    status_key = "No Record"
                    status_color = "#64748b"
                    trend_code = None
                    trend_label = None
                    obs_time = str(node.get("time") or updated_pkt)

                is_stale = bool(node.get("stale", False))

                station_status_lookup[st.id] = (status_key if has_live_record else "No Data", status_color)
                status_counts[status_key] = status_counts.get(status_key, 0) + 1
                if has_live_record and FLOOD_STATUS_RANK.get(status_key, -2) >= 1:
                    stations_in_flood += 1

                if q_val is not None:
                    if peak_discharge is None or q_val > peak_discharge["cusecs"]:
                        peak_discharge = {
                            "id": st.id,
                            "name": st.name,
                            "river": st.river,
                            "cusecs": round(q_val, 1),
                            "status": status_key,
                        }

                fill_pct = None
                level_margin_m = None
                if st.category == "storage" and lvl_m is not None and st.max_level_m:
                    fill_pct = round(min(100.0, (lvl_m / st.max_level_m) * 100.0), 1)
                    level_margin_m = round(st.max_level_m - lvl_m, 2)
                    if level_margin_m <= 5.0:
                        reservoirs_near_max += 1

                badge_text = f"{int(round(q_val)):,}" if q_val is not None else "No record"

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
                        "source_agency": "PMD FFD (Live)",
                        "ffd_station_name": ffd_name,
                        "obs_time": obs_time,
                        "us_cusecs": inflow,
                        "ds_cusecs": downstream,
                        "flow_kind": primary if use_page else "discharge",
                        "station_page_reading": use_page,
                        "peak_cusecs": round(q_val, 1) if q_val is not None else None,
                        "level_ft": round(lvl_ft, 3) if lvl_ft is not None else None,
                        "level_m": lvl_m,
                        "max_level_ft": st.max_level_ft if st.category == "storage" else None,
                        "max_level_m": st.max_level_m if st.category == "storage" else None,
                        "fill_pct": fill_pct,
                        "level_margin_m": level_margin_m,
                        "flood_status": status_key,
                        "flood_status_color": status_color,
                        "next_24h_status": "No Data",
                        "next_24h_color": "#64748b",
                        "trend": trend_code,
                        "trend_label": trend_label,
                        "stale": is_stale,
                        "map_badge_text": badge_text,
                        "weather": weather_payload,
                    }
                )
            else:
                bulletin = (india or {}).get(st.id)
                status_key = "Level Only (CWC)" if bulletin else "No Record"
                status_color = FLOOD_STATUS_META[status_key]["color"] if bulletin else "#64748b"
                # Weekly reservoir data is outside the PMD discharge classification.
                station_status_lookup[st.id] = ("No Data", "#64748b")
                status_counts[status_key] = status_counts.get(status_key, 0) + 1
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
                        "ffd_station_name": None,
                        "obs_time": None,
                        "us_cusecs": None,
                        "ds_cusecs": None,
                        "peak_cusecs": None,
                        "level_ft": None,
                        "level_m": None,
                        "max_level_ft": st.max_level_ft if st.category == "storage" else None,
                        "max_level_m": st.max_level_m if st.category == "storage" else None,
                        "fill_pct": None,
                        "level_margin_m": None,
                        "flood_status": status_key,
                        "flood_status_color": status_color,
                        "next_24h_status": "No Data",
                        "next_24h_color": "#64748b",
                        "trend": None,
                        "trend_label": None,
                        "stale": False,
                        "map_badge_text": "No record",
                        "weather": weather_payload,
                    }
                )

                if bulletin:
                    active_indian_reservoirs += 1
                    level = bulletin["level_m"]
                    pct = bulletin["fill_pct"]
                    frl = bulletin["max_level_m"] or st.max_level_m
                    margin = round(frl - level, 3) if frl is not None and level is not None else None
                    if margin is not None and margin <= 5:
                        reservoirs_near_max += 1
                    if level is not None:
                        badge = f"{level:.2f} m"
                    elif pct is not None:
                        badge = f"{pct:.1f}%"
                    else:
                        badge = f"{bulletin['storage_bcm']:.3f} BCM"
                    stations_out[-1].update(
                        bulletin,
                        source_agency="CWC weekly bulletin via wrislib",
                        max_level_m=frl,
                        max_level_ft=round(frl / FT_TO_M, 2) if frl is not None else None,
                        level_margin_m=margin,
                        map_badge_text=badge,
                    )

            if st.id in STATION_PATHS:
                stations_out[-1].update(
                    ffd_url=FFD_SOURCE_URL + STATION_PATHS[st.id],
                    daily=page.get("daily", []),
                    daily_stale=page.get("daily_stale", False),
                )

        # River segment statuses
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
                "color": chosen[1] if chosen[0] != "No Data" else "#64748b",
            }

        # Build 6-river live summary strictly from our 18 Pakistan stations (no outside stations)
        rivers_summary: list[dict[str, Any]] = []
        for river_name in PAKISTAN_RIVERS_ORDER:
            all_river_sts = [
                s for s in stations_out if s["country"] == "Pakistan" and s["river"] == river_name
            ]
            if not all_river_sts:
                continue
            recorded_sts = [s for s in all_river_sts if s["peak_cusecs"] is not None]
            if recorded_sts:
                top_st = max(
                    recorded_sts,
                    key=lambda s: (FLOOD_STATUS_RANK.get(s["flood_status"], -2), s["peak_cusecs"] or 0.0),
                )
                rivers_summary.append(
                    {
                        "river": river_name,
                        "status": top_st["flood_status"],
                        "status_color": top_st["flood_status_color"],
                        "station": top_st["name"],
                        "discharge_text": top_st["map_badge_text"],
                        "discharge_cusecs": top_st["peak_cusecs"],
                        "trend": top_st["trend"],
                        "trend_label": top_st["trend_label"],
                        "forecast_label": None,
                    }
                )
            else:
                first_st = all_river_sts[0]
                rivers_summary.append(
                    {
                        "river": river_name,
                        "status": "No Record",
                        "status_color": "#64748b",
                        "station": first_st["name"],
                        "discharge_text": "No record",
                        "discharge_cusecs": None,
                        "trend": None,
                        "trend_label": None,
                        "forecast_label": None,
                    }
                )

        nat = raw.get("national") or {}
        nat_status, nat_color = _map_ffd_status(nat.get("status"))
        headline_obj = raw.get("headline") or {}

        return {
            "mode": "live",
            "station_pages_loaded": pages is not None,
            "source": "PMD Flood Forecasting Division (FFD Lahore)",
            "source_url": FFD_SOURCE_URL,
            "data_provider_note": "Live river flows & reservoir levels from WAPDA & Provincial Irrigation Departments via PMD FFD. Weekly Indian reservoir storage and levels from CWC via wrislib. Weather from Open-Meteo.",
            "weather_source": (weather_bundle or {}).get("source"),
            "weather_updated_pkt": (weather_bundle or {}).get("updated_pkt"),
            "updated_pkt": updated_pkt,
            "updated_iso": updated_iso,
            "fetched_at": fetched_at_iso,
            "cached": cached,
            "date": date_only,
            "next_date": date_only,
            "headline": headline_obj.get("en") or nat.get("label") or "Live river status",
            "national_status": nat_status,
            "national_status_color": nat_color,
            "rivers_summary": rivers_summary,
            "summary": {
                "active_hydro_stations": active_live_stations + active_indian_reservoirs,
                "active_pakistan_stations": active_live_stations,
                "active_indian_reservoirs": active_indian_reservoirs,
                "active_weather_stations": len(temps),
                "total_stations": len(BASIN_STATIONS),
                "stations_in_flood": stations_in_flood,
                "reservoirs_near_max": reservoirs_near_max,
                "peak_discharge": peak_discharge,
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

    def _get_status(self, force_refresh: bool) -> dict[str, Any]:
        if not force_refresh and self._raw and time.monotonic() - self._raw_ts < self.ttl_seconds:
            return self._raw
        try:
            self._raw = self._fetch_raw_json()
            self._raw_ts = time.monotonic()
            return self._raw
        except (OSError, ValueError, RuntimeError) as exc:
            logger.warning("PMD river status unavailable: %s", exc)
            return {}

    def get_live_pakistan_snapshot(self, *, force_refresh: bool = False, quick: bool = False) -> dict[str, Any]:
        # Coalesce simultaneous refreshes, including React StrictMode's second request.
        started = time.monotonic()
        with self._lock:
            refreshed_while_waiting = self._cache_ts >= started
            fresh = started - self._cache_ts < self.ttl_seconds
            if self._cache_payload and (refreshed_while_waiting or (not force_refresh and fresh)):
                return {**self._cache_payload, "cached": True}

            with ThreadPoolExecutor(max_workers=3) as pool:
                status = pool.submit(self._get_status, force_refresh)
                weather = pool.submit(live_weather_service.get_live_basin_weather, force_refresh=force_refresh)
                if quick and not status.result().get("nodes"):
                    quick = False
                india = None if quick else pool.submit(get_india_readings, self._cache_payload)
                pages = None if quick else fetch_station_pages()
                raw = status.result()
                bulletins = india.result() if india else {}

            if not raw.get("nodes") and not any(p.get("primary") for p in (pages or {}).values()):
                if not bulletins:
                    if self._cache_payload:
                        return {
                            **self._cache_payload, "cached": True,
                            "stale_cache_warning": "Refresh failed. Showing the last saved snapshot.",
                        }
                    raise RuntimeError("PMD and CWC station readings are unavailable.")

            warning = None
            if pages is not None:
                try:
                    save_records(self.storage_dir, pages)
                except (OSError, KeyError, ValueError) as exc:
                    logger.warning("Could not update FFD CSV files: %s", exc)
                    warning = "Could not save this refresh. Showing the available PMD tables."

            result = self.normalize_ffd_payload(
                raw,
                fetched_at_iso=datetime.now(timezone.utc).isoformat(),
                cached=False,
                weather_bundle=weather.result(),
                pages=pages,
                india=bulletins,
            )
            if warning:
                result["storage_warning"] = warning
            if pages is not None:
                self._cache_payload = result
                self._cache_ts = time.monotonic()
            return result


live_ffd_service = LiveFFDService()
