"""Recent weekly Central Water Commission bulletins for the three Indian dams."""

from __future__ import annotations

import io
import logging
import math
import ssl
import urllib.request
from datetime import date, datetime, timedelta, timezone
from typing import Any, Iterable

logger = logging.getLogger(__name__)
IST = timezone(timedelta(hours=5, minutes=30))
CWC_WEEKLY_BULLETIN_URL = (
    "https://github.com/iamsaswata/wrislib/releases/download/data-latest/cwc_weekly_bulletins.parquet"
)
# CWC reservoir ID -> basin station ID and exact lookup name.
RESERVOIRS = {
    "D00993": ("gobind_sagar_bhakra", "Gobind Sagar"),
    "D00579": ("pong", "Pong Dam"),
    "D03535": ("thein_ranjit_sagar", "Thein Dam"),
}
METRICS = ("storage_pct", "storage_bcm", "level_m")


def _number(value: Any) -> float | None:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None


def _fetch_rows(start: date, end: date) -> list[dict[str, Any]]:
    # Read only the required CWC weekly bulletin columns via pyarrow to avoid pulling geopandas/pyogrio/pandas into Vercel Lambdas.
    import pyarrow.parquet as pq

    req = urllib.request.Request(
        CWC_WEEKLY_BULLETIN_URL,
        headers={
            "User-Agent": "HydroVision/2.0 (Indus Basin Hydrological Research Platform)",
        },
    )
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=12, context=ctx) as resp:
        if resp.status != 200:
            raise RuntimeError(f"CWC weekly bulletin returned HTTP {resp.status}")
        raw = resp.read()

    table = pq.read_table(
        io.BytesIO(raw),
        columns=["reservoir_id", "date", "level_m", "storage_bcm", "storage_pct", "frl_m"],
        filters=[("reservoir_id", "in", list(RESERVOIRS.keys()))],
    )
    return table.to_pylist()


def _normalize(rows: Iterable[dict[str, Any]], start: date, end: date) -> dict[str, list[dict[str, Any]]]:
    by_station = {}
    for row in rows:
        reservoir = RESERVOIRS.get(row.get("reservoir_id"))
        if not reservoir:
            continue
        try:
            day = date.fromisoformat(str(row["date"])[:10])
        except (KeyError, ValueError):
            continue
        if not start <= day <= end:
            continue
        values = {key: _number(row.get(key)) for key in METRICS}
        if all(value is None for value in values.values()):
            continue
        station_id, _ = reservoir
        by_station.setdefault(station_id, {})[day] = {
            "date": day.isoformat(), **values, "frl_m": _number(row.get("frl_m")),
        }
    return {key: [points[d] for d in sorted(points)] for key, points in by_station.items()}


def get_india_readings(previous: dict[str, Any] | None = None) -> dict[str, dict[str, Any]]:
    end = datetime.now(IST).date()
    start = end - timedelta(days=45)
    try:
        readings = _normalize(_fetch_rows(start, end), start, end)
    except Exception as exc:
        logger.warning("CWC weekly lookup failed: %s", exc)
        readings = {}

    saved = {st["id"]: st.get("weekly", []) for st in (previous or {}).get("stations", [])}
    result = {}
    for station_id, _ in RESERVOIRS.values():
        weekly = readings.get(station_id)
        fallback = not weekly
        if fallback:
            weekly = [p for p in saved.get(station_id, []) if start.isoformat() <= p["date"] <= end.isoformat()]
        if not weekly:
            continue
        latest = weekly[-1]
        result[station_id] = {
            "weekly": weekly,
            "obs_time": latest["date"],
            "level_m": latest["level_m"],
            "storage_bcm": latest["storage_bcm"],
            "fill_pct": latest["storage_pct"],
            "max_level_m": latest["frl_m"],
            "stale": fallback or (end - date.fromisoformat(latest["date"])).days > 7,
            "bulletin_fallback": fallback,
        }
    return result
