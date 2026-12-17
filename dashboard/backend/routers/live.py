"""Live Pakistan River Status API router (PMD Flood Forecasting Division, Lahore)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from backend.live_ffd import live_ffd_service

router = APIRouter(prefix="/api/live", tags=["Live PMD FFD"])


@router.get("/pakistan")
def get_live_pakistan_rivers(
    refresh: bool = Query(False, description="Bypass 5-minute server cache and fetch live from PMD FFD"),
) -> dict[str, Any]:
    try:
        return live_ffd_service.get_live_pakistan_snapshot(force_refresh=refresh)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
