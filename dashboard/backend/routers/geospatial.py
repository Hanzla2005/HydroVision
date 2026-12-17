"""Geospatial FeatureCollection endpoint returning strictly georeferenced analyses."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request

from backend.schemas import GeospatialResponse

router = APIRouter(prefix="/api/geospatial", tags=["Geospatial"])


@router.get("", response_model=GeospatialResponse)
def get_geospatial(request: Request) -> dict[str, Any]:
    db = request.app.state.db
    _, all_rows = db.list_analyses(limit=500, offset=0)

    geo_rows = [r for r in all_rows if r["georeferenced"]]
    non_geo_count = len(all_rows) - len(geo_rows)
    latest_at = all_rows[0]["created_at"] if all_rows else None

    features: list[dict[str, Any]] = []
    min_lons: list[float] = []
    min_lats: list[float] = []
    max_lons: list[float] = []
    max_lats: list[float] = []

    for r in geo_rows:
        if r.get("bbox"):
            b = r["bbox"]
            min_lons.append(float(b[0]))
            min_lats.append(float(b[1]))
            max_lons.append(float(b[2]))
            max_lats.append(float(b[3]))
        elif r.get("center_lon") is not None and r.get("center_lat") is not None:
            min_lons.append(float(r["center_lon"]))
            max_lons.append(float(r["center_lon"]))
            min_lats.append(float(r["center_lat"]))
            max_lats.append(float(r["center_lat"]))

        gj_path = r.get("geojson_path")
        if gj_path and Path(gj_path).exists():
            fc = json.loads(Path(gj_path).read_text(encoding="utf-8"))
            for feat in fc.get("features", []):
                features.append(feat)

    bounds = (
        [min(min_lons), min(min_lats), max(max_lons), max(max_lats)]
        if min_lons
        else None
    )

    return {
        "type": "FeatureCollection",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "latest_analysis_at": latest_at,
        "data_mode_notice": (
            "Displays verified predictions from analyzed satellite/aerial imagery. "
            "Not a live continuous satellite telemetry stream."
        ),
        "total_georeferenced_regions": len(geo_rows),
        "total_non_georeferenced_analyses": non_geo_count,
        "bounds": bounds,
        "regions": geo_rows,
        "features": features,
    }
