"""Live Pakistan River Status API router (PMD Flood Forecasting Division, Lahore)."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from backend.live_ffd import live_ffd_service

router = APIRouter(prefix="/api/live", tags=["Live PMD FFD"])


@router.get("/pakistan")
def get_live_pakistan_rivers(
    quick: bool = Query(False, description="Return the status feed first if station tables are not cached"),
    refresh: bool = Query(False, description="Bypass 5-minute server cache and fetch live from PMD FFD"),
) -> dict[str, Any]:
    try:
        return live_ffd_service.get_live_pakistan_snapshot(force_refresh=refresh, quick=quick)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/pakistan/export")
def export_pakistan_readings(dataset: Literal["live", "history"]) -> FileResponse:
    """Export the station page readings saved by the current server."""
    try:
        snapshot = live_ffd_service.get_live_pakistan_snapshot()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    path = live_ffd_service.storage_dir / f"ffd_{dataset}.csv"
    if snapshot.get("storage_warning") or not path.is_file():
        raise HTTPException(status_code=503, detail="PMD station CSV unavailable.")
    if dataset == "live" and (
        snapshot.get("stale_cache_warning") or not any(st.get("station_page_reading") for st in snapshot["stations"])
    ):
        raise HTTPException(status_code=503, detail="No current station pages available.")
    return FileResponse(path, media_type="text/csv", filename=path.name)
