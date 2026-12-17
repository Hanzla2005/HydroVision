"""Health and platform telemetry router (100% real DB & experiment stats)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter

from backend.config import settings
from backend.historical_store import historical_store
from backend.model_lab import model_lab

router = APIRouter(prefix="/api", tags=["Health"])


@router.get("/health")
def health_check() -> dict[str, Any]:
    hist = historical_store.get_summary()
    attached = model_lab.list_attached_models()
    return {
        "status": "healthy" if hist["total_hydro_rows"] > 0 else "degraded",
        "app_name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "tagline": settings.TAGLINE,
        "environment": "Vercel Fluid Compute" if settings.IS_VERCEL else settings.ENV,
        "total_stations": hist["total_stations"],
        "pakistan_points": hist["pakistan_ffc"]["points"],
        "india_points": hist["india_cwc"]["points"],
        "weather_points": hist["weather"]["points"],
        "total_hydro_rows": hist["total_hydro_rows"],
        "total_weather_rows": hist["total_weather_rows"],
        "date_range": f"{hist['min_date']} to {hist['max_date']}",
        "attached_models_count": len(attached),
        "google_maps_configured": settings.GOOGLE_MAPS_API_KEY_CONFIGURED,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
