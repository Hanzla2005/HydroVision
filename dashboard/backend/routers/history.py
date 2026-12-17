"""Analysis history & bulk export router."""

from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse, Response

from backend.schemas import AnalysisListResponse

router = APIRouter(prefix="/api/history", tags=["History"])


@router.get("", response_model=AnalysisListResponse)
def get_history(
    request: Request,
    search: str | None = Query(None),
    status: str | None = Query(None, pattern="^(flooded|non_flooded|all)$"),
    severity: str | None = Query(None),
    georeferenced: bool | None = Query(None),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    db = request.app.state.db
    clean_status = None if status in (None, "all") else status
    total, items = db.list_analyses(
        search=search,
        status=clean_status,
        severity=severity,
        georeferenced=georeferenced,
        limit=limit,
        offset=offset,
    )
    return {"total": total, "items": items}


@router.get("/export")
def export_history(
    request: Request,
    format: str = Query("csv", pattern="^(csv|json)$"),
    search: str | None = Query(None),
    status: str | None = Query(None, pattern="^(flooded|non_flooded|all)$"),
    severity: str | None = Query(None),
) -> Response:
    db = request.app.state.db
    clean_status = None if status in (None, "all") else status
    _, items = db.list_analyses(
        search=search,
        status=clean_status,
        severity=severity,
        limit=500,
        offset=0,
    )

    if format == "json":
        cleaned = [{k: v for k, v in r.items() if k != "geojson_path"} for r in items]
        return JSONResponse(
            content={"total": len(cleaned), "items": cleaned},
            headers={"Content-Disposition": 'attachment; filename="floodlens_history.json"'},
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id",
            "region_name",
            "country",
            "source_type",
            "filename",
            "created_at",
            "acquisition_date",
            "georeferenced",
            "center_lat",
            "center_lon",
            "prediction_label",
            "severity",
            "flood_coverage_pct",
            "water_coverage_pct",
            "mean_confidence",
            "affected_area_km2",
            "total_area_km2",
            "inference_ms",
            "model_name",
        ]
    )
    for r in items:
        writer.writerow(
            [
                r["id"],
                r["region_name"],
                r.get("country") or "",
                r["source_type"],
                r["filename"],
                r["created_at"],
                r.get("acquisition_date") or "",
                r["georeferenced"],
                r.get("center_lat") if r.get("center_lat") is not None else "",
                r.get("center_lon") if r.get("center_lon") is not None else "",
                r["prediction_label"],
                r["severity"],
                r["flood_coverage_pct"],
                r["water_coverage_pct"],
                r["mean_confidence"],
                r.get("affected_area_km2") if r.get("affected_area_km2") is not None else "",
                r.get("total_area_km2") if r.get("total_area_km2") is not None else "",
                r["inference_ms"],
                r["model_name"],
            ]
        )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="floodlens_history.csv"'},
    )
