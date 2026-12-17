"""Live Pakistan River Discharge & Reservoir Level Service (PMD Flood Forecasting Division).

Fetches the official public river-status JSON feed published by the Flood Forecasting Division
(FFD Lahore, Pakistan Meteorological Department) at https://ffd.pmd.gov.pk/home/river-status.

Strictly limited to our 21 monitoring locations:
- 18 Pakistan FFC stations mapped directly to exact live PMD FFD values, statuses, trends, and dam levels.
- 3 India CWC storage reservoirs honestly labeled 'No Live Feed' (covered in Historical Archive 2001–2022).
- Zero external/unmonitored points included.
"""

from __future__ import annotations

import json
import logging
import ssl
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any

from backend.basin_network import (
    BASIN_STATIONS,
    FLOOD_STATUS_META,
    FLOOD_STATUS_RANK,
    FLOW_SEGMENTS,
)
from backend.live_weather import live_weather_service

logger = logging.getLogger("hydrovision.live_ffd")

FFD_SOURCE_URL = "https://ffd.pmd.gov.pk/"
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


class LiveFFDService:
    """Fetches, caches, and normalizes live official PMD FFD readings for our 18 Pakistan stations."""

    def __init__(self, ttl_seconds: int = CACHE_TTL_SECONDS) -> None:
        self.ttl_seconds = ttl_seconds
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
    ) -> dict[str, Any]:
        """Transform raw PMD FFD JSON + optional live 21-station weather strictly for our 21 basin stations."""
        nodes: dict[str, dict[str, Any]] = raw.get("nodes") or {}
        station_nodes_by_id: dict[str, tuple[str, dict[str, Any]]] = {}
        for ffd_name, st_id in FFD_NODE_TO_STATION_ID.items():
            if ffd_name in nodes:
                station_nodes_by_id[st_id] = (ffd_name, nodes[ffd_name])

        weather_map: dict[str, dict[str, Any]] = (weather_bundle or {}).get("stations") or {}

        updated_pkt = str(raw.get("updated") or "")
        updated_iso = str(raw.get("updated_iso") or "")
        date_only = updated_iso[:10] if len(updated_iso) >= 10 else datetime.now(timezone.utc).date().isoformat()

        stations_out: list[dict[str, Any]] = []
        status_counts: dict[str, int] = {k: 0 for k in FLOOD_STATUS_META}
        status_counts["No Record"] = 0
        station_status_lookup: dict[str, tuple[str, str]] = {}

        active_live_stations = 0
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
            if entry is not None:
                ffd_name, node = entry
                raw_q = _parse_number(node.get("discharge"))
                # PMD FFD reports '0' when no live downstream release/reading is recorded; treat <= 0 as no live record
                q_val = raw_q if (raw_q is not None and raw_q > 0) else None
                lvl_ft = _parse_number(node.get("level"))
                lvl_m = round(lvl_ft * FT_TO_M, 2) if lvl_ft is not None else None
                has_live_record = q_val is not None or lvl_ft is not None

                if has_live_record:
                    active_live_stations += 1
                    status_key, status_color = _map_ffd_status(node.get("status"))
                    trend_code: str | None = str(node.get("trend") or "right").lower()
                    trend_label: str | None = TREND_LABELS.get(trend_code, "Steady")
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
                        "us_cusecs": None,
                        "ds_cusecs": round(q_val, 1) if q_val is not None else None,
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
                status_key = "No Record"
                status_color = "#64748b"
                station_status_lookup[st.id] = ("No Data", status_color)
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
            recorded_sts = [s for s in all_river_sts if s["ds_cusecs"] is not None]
            if recorded_sts:
                top_st = max(
                    recorded_sts,
                    key=lambda s: (FLOOD_STATUS_RANK.get(s["flood_status"], -2), s["ds_cusecs"] or 0.0),
                )
                rivers_summary.append(
                    {
                        "river": river_name,
                        "status": top_st["flood_status"],
                        "status_color": top_st["flood_status_color"],
                        "station": top_st["name"],
                        "discharge_text": top_st["map_badge_text"],
                        "discharge_cusecs": top_st["ds_cusecs"],
                        "trend": top_st["trend"] or "right",
                        "trend_label": top_st["trend_label"] or "Steady",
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
            "source": "PMD Flood Forecasting Division (FFD Lahore)",
            "source_url": FFD_SOURCE_URL,
            "data_provider_note": "Live river outflow & reservoir levels from WAPDA & Provincial Irrigation Departments via PMD FFD; live 21-station meteorology from Open-Meteo.",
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
                "active_hydro_stations": active_live_stations,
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

    def get_live_pakistan_snapshot(self, *, force_refresh: bool = False) -> dict[str, Any]:
        now = time.monotonic()
        if (
            not force_refresh
            and self._cache_payload is not None
            and (now - self._cache_ts) < self.ttl_seconds
        ):
            return {**self._cache_payload, "cached": True}

        try:
            raw = self._fetch_raw_json()
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, RuntimeError) as exc:
            logger.warning("Live PMD FFD fetch failed: %s", exc)
            if self._cache_payload is not None:
                return {
                    **self._cache_payload,
                    "cached": True,
                    "stale_cache_warning": f"Showing last cached PMD reading (live refresh failed: {exc})",
                }
            raise RuntimeError(f"Could not reach PMD FFD live feed ({FFD_STATUS_ENDPOINT}): {exc}") from exc

        weather_bundle = live_weather_service.get_live_basin_weather(force_refresh=force_refresh)
        fetched_at_iso = datetime.now(timezone.utc).isoformat()
        normalized = self.normalize_ffd_payload(
            raw,
            fetched_at_iso=fetched_at_iso,
            cached=False,
            weather_bundle=weather_bundle,
        )
        self._cache_payload = normalized
        self._cache_ts = now
        return normalized


live_ffd_service = LiveFFDService()
