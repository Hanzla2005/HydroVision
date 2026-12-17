"""Live 21-Station Meteorology Service (Open-Meteo Public API).

Fetches real-time weather observations and 7-day cumulative rainfall for all
21 Indus Basin monitoring points (18 Pakistan FFC + 3 India CWC) in a single
batched HTTP request to Open-Meteo (https://api.open-meteo.com/v1/forecast).

No API key required; results are cached in memory for 10 minutes and degrade
gracefully if the upstream weather service is unreachable.
"""

from __future__ import annotations

import json
import logging
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any

from backend.basin_network import BASIN_STATIONS

logger = logging.getLogger("hydrovision.live_weather")

OPEN_METEO_ENDPOINT = "https://api.open-meteo.com/v1/forecast"
WEATHER_CACHE_TTL_SECONDS = 600

# Standard WMO weather interpretation codes
WMO_CODE_LABELS: dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Freezing drizzle",
    57: "Heavy freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snow",
    73: "Moderate snow",
    75: "Heavy snow",
    77: "Snow grains",
    80: "Rain showers",
    81: "Moderate showers",
    82: "Violent showers",
    85: "Snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm + hail",
    99: "Severe thunderstorm",
}


def decode_wmo_code(code: Any) -> str | None:
    if code is None:
        return None
    try:
        return WMO_CODE_LABELS.get(int(code), f"Code {int(code)}")
    except (TypeError, ValueError):
        return None


def _round_opt(val: Any, digits: int = 1) -> float | None:
    if val is None:
        return None
    try:
        return round(float(val), digits)
    except (TypeError, ValueError):
        return None


class LiveWeatherService:
    """Fetches and caches live weather for all 21 Indus Basin coordinates."""

    def __init__(self, ttl_seconds: int = WEATHER_CACHE_TTL_SECONDS) -> None:
        self.ttl_seconds = ttl_seconds
        self._cache: dict[str, Any] | None = None
        self._cache_ts: float = 0.0

    def _build_url(self) -> str:
        lats = ",".join(f"{st.lat:.4f}" for st in BASIN_STATIONS)
        lons = ",".join(f"{st.lon:.4f}" for st in BASIN_STATIONS)
        params = urllib.parse.urlencode(
            {
                "latitude": lats,
                "longitude": lons,
                "current": "temperature_2m,relative_humidity_2m,precipitation,rain,weather_code,wind_speed_10m",
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
                "past_days": "6",
                "forecast_days": "1",
                "timezone": "Asia/Karachi",
            }
        )
        return f"{OPEN_METEO_ENDPOINT}?{params}"

    def _fetch_raw_batch(self) -> list[dict[str, Any]]:
        url = self._build_url()
        req = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": "HydroVision/2.0 (Indus Basin Hydrological Research Platform)",
            },
        )
        ctx = ssl.create_default_context()
        with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
            if resp.status != 200:
                raise RuntimeError(f"Open-Meteo returned HTTP {resp.status}")
            payload = json.loads(resp.read().decode("utf-8"))
            if isinstance(payload, dict):
                return [payload]
            if isinstance(payload, list):
                return payload
            raise RuntimeError("Unexpected Open-Meteo response structure")

    def normalize_batch(self, raw_list: list[dict[str, Any]], *, fetched_at_iso: str) -> dict[str, Any]:
        by_station: dict[str, dict[str, Any]] = {}
        observed_time: str | None = None

        for idx, st in enumerate(BASIN_STATIONS):
            if idx >= len(raw_list):
                break
            item = raw_list[idx] or {}
            cur = item.get("current") or {}
            daily = item.get("daily") or {}

            cur_time = cur.get("time")
            if cur_time and not observed_time:
                observed_time = str(cur_time).replace("T", " ") + " PKT"

            precip_list = daily.get("precipitation_sum") or []
            tmax_list = daily.get("temperature_2m_max") or []
            tmin_list = daily.get("temperature_2m_min") or []

            valid_precips = [float(v) for v in precip_list if v is not None]
            today_rain = _round_opt(precip_list[-1], 2) if precip_list else _round_opt(cur.get("precipitation"), 2)
            # Ensure today's rain is at least current instantaneous precipitation if daily sum lags
            cur_precip = _round_opt(cur.get("precipitation"), 2)
            if today_rain is None:
                today_rain = cur_precip
            elif cur_precip is not None and cur_precip > today_rain:
                today_rain = cur_precip

            rain_7d = round(sum(valid_precips), 2) if valid_precips else today_rain
            temp_max = _round_opt(tmax_list[-1], 1) if tmax_list else None
            temp_min = _round_opt(tmin_list[-1], 1) if tmin_list else None
            wmo_code = cur.get("weather_code")

            by_station[st.id] = {
                "rain_mm": today_rain,
                "rain_7d_mm": rain_7d,
                "t2m_c": _round_opt(cur.get("temperature_2m"), 1),
                "rh2m_pct": _round_opt(cur.get("relative_humidity_2m"), 1),
                "temp_max_c": temp_max,
                "temp_min_c": temp_min,
                "wind_kmh": _round_opt(cur.get("wind_speed_10m"), 1),
                "weather_code": int(wmo_code) if wmo_code is not None else None,
                "weather_label": decode_wmo_code(wmo_code),
                "observed_at": str(cur_time).replace("T", " ") + " PKT" if cur_time else observed_time,
            }

        return {
            "source": "Open-Meteo (Live 21-Station Meteorology)",
            "source_url": "https://open-meteo.com/",
            "updated_pkt": observed_time,
            "fetched_at": fetched_at_iso,
            "stations": by_station,
        }

    def get_live_basin_weather(self, *, force_refresh: bool = False) -> dict[str, Any] | None:
        now = time.monotonic()
        if (
            not force_refresh
            and self._cache is not None
            and (now - self._cache_ts) < self.ttl_seconds
        ):
            return self._cache

        try:
            raw_list = self._fetch_raw_batch()
            normalized = self.normalize_batch(
                raw_list, fetched_at_iso=datetime.now(timezone.utc).isoformat()
            )
            self._cache = normalized
            self._cache_ts = now
            return normalized
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, RuntimeError, OSError) as exc:
            logger.warning("Live Open-Meteo weather fetch failed: %s", exc)
            return self._cache


live_weather_service = LiveWeatherService()
