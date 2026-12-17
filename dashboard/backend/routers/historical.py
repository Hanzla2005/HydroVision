"""Historical Reservoir, River Discharge & Weather API endpoints."""

from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse, Response

from backend.historical_store import historical_store

router = APIRouter(prefix="/api/historical", tags=["Historical Data"])


def _validate_date(d: str) -> str:
    try:
        datetime.strptime(d, "%Y-%m-%d")
        return d
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail="Invalid date format. Expected YYYY-MM-DD."
        ) from exc


@router.get("/summary")
def get_historical_summary() -> dict[str, Any]:
    return historical_store.get_summary()


@router.get("/snapshot")
def get_historical_snapshot(
    date: str = Query(..., description="Historical date in YYYY-MM-DD format"),
) -> dict[str, Any]:
    clean_date = _validate_date(date)
    return historical_store.get_snapshot(clean_date)


@router.get("/station/{station_id}")
def get_station_history(
    station_id: str,
    date: str | None = Query(None, description="Center date YYYY-MM-DD"),
    window_days: int = Query(30, ge=7, le=366),
    start_date: str | None = Query(None),
    end_date: str | None = Query(None),
) -> dict[str, Any]:
    if date:
        _validate_date(date)
    if start_date:
        _validate_date(start_date)
    if end_date:
        _validate_date(end_date)
    try:
        return historical_store.get_station_timeseries(
            station_id,
            center_date=date,
            window_days=window_days,
            start_date=start_date,
            end_date=end_date,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/peaks")
def get_historical_peaks() -> dict[str, Any]:
    return historical_store.get_station_peaks()


@router.get("/export")
def export_historical_snapshot(
    date: str = Query(..., description="Historical date YYYY-MM-DD"),
    format: str = Query("csv", pattern="^(csv|json)$"),
) -> Response:
    clean_date = _validate_date(date)
    snap = historical_store.get_snapshot(clean_date)

    if format == "json":
        return JSONResponse(
            content=snap,
            headers={
                "Content-Disposition": f'attachment; filename="floodlens_basin_{clean_date}.json"'
            },
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "date",
            "num",
            "station_id",
            "station_name",
            "country",
            "river",
            "category",
            "obs_time",
            "us_cusecs",
            "ds_cusecs",
            "level_ft",
            "level_m",
            "max_level_ft",
            "max_level_m",
            "flood_status",
            "next_24h_status",
            "rain_mm",
            "rain_7d_mm",
            "t2m_c",
            "rh2m_pct",
        ]
    )
    for st in snap["stations"]:
        w = st["weather"]
        writer.writerow(
            [
                clean_date,
                st["num"],
                st["id"],
                st["name"],
                st["country"],
                st["river"],
                st["category"],
                st["obs_time"] or "",
                st["us_cusecs"] if st["us_cusecs"] is not None else "",
                st["ds_cusecs"] if st["ds_cusecs"] is not None else "",
                st["level_ft"] if st["level_ft"] is not None else "",
                st["level_m"] if st["level_m"] is not None else "",
                st["max_level_ft"] if st["max_level_ft"] is not None else "",
                st["max_level_m"] if st["max_level_m"] is not None else "",
                st["flood_status"],
                st["next_24h_status"],
                w["rain_mm"] if w["rain_mm"] is not None else "",
                w["rain_7d_mm"] if w["rain_7d_mm"] is not None else "",
                w["t2m_c"] if w["t2m_c"] is not None else "",
                w["rh2m_pct"] if w["rh2m_pct"] is not None else "",
            ]
        )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="floodlens_basin_{clean_date}.csv"'
        },
    )
