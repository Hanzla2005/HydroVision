"""Analysis results retrieval, deletion, and multi-format export router."""

from __future__ import annotations

import csv
import io
import json
import shutil
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response

from backend.config import settings
from backend.schemas import AnalysisDetailResponse, AnalysisListResponse

router = APIRouter(prefix="/api/results", tags=["Results"])


def _load_geojson(record: dict[str, Any]) -> dict[str, Any] | None:
    gj_path = record.get("geojson_path")
    if gj_path and Path(gj_path).exists():
        return json.loads(Path(gj_path).read_text(encoding="utf-8"))
    return None


@router.get("", response_model=AnalysisListResponse)
def list_results(
    request: Request,
    search: str | None = Query(None),
    status: str | None = Query(None, pattern="^(flooded|non_flooded|all)$"),
    severity: str | None = Query(None),
    georeferenced: bool | None = Query(None),
    limit: int = Query(100, ge=1, le=500),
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


@router.get("/{analysis_id}", response_model=AnalysisDetailResponse)
def get_result(analysis_id: str, request: Request) -> dict[str, Any]:
    db = request.app.state.db
    record = db.get_by_id(analysis_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Analysis '{analysis_id}' not found.")
    geojson = _load_geojson(record)
    return {**record, "geojson": geojson}


@router.delete("/{analysis_id}")
def delete_result(analysis_id: str, request: Request) -> dict[str, Any]:
    db = request.app.state.db
    record = db.get_by_id(analysis_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Analysis '{analysis_id}' not found.")
    deleted = db.delete_by_id(analysis_id)
    out_dir = settings.OUTPUTS_DIR / analysis_id
    if out_dir.exists() and out_dir.is_dir():
        shutil.rmtree(out_dir, ignore_errors=True)
    return {"deleted": deleted, "id": analysis_id}


@router.get("/{analysis_id}/export")
def export_result(
    analysis_id: str,
    request: Request,
    format: str = Query("json", pattern="^(json|csv|geojson|mask|overlay|heatmap)$"),
) -> Response:
    db = request.app.state.db
    record = db.get_by_id(analysis_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Analysis '{analysis_id}' not found.")

    out_dir = settings.OUTPUTS_DIR / analysis_id

    if format == "json":
        payload = {**record, "geojson": _load_geojson(record)}
        payload.pop("geojson_path", None)
        return JSONResponse(
            content=payload,
            headers={"Content-Disposition": f'attachment; filename="floodlens_{analysis_id}.json"'},
        )

    if format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "id",
                "region_name",
                "country",
                "filename",
                "created_at",
                "georeferenced",
                "center_lat",
                "center_lon",
                "prediction_label",
                "severity",
                "flood_coverage_pct",
                "water_coverage_pct",
                "dry_coverage_pct",
                "mean_confidence",
                "affected_area_km2",
                "permanent_water_area_km2",
                "total_area_km2",
                "inference_ms",
                "model_name",
            ]
        )
        writer.writerow(
            [
                record["id"],
                record["region_name"],
                record.get("country") or "",
                record["filename"],
                record["created_at"],
                record["georeferenced"],
                record.get("center_lat") if record.get("center_lat") is not None else "",
                record.get("center_lon") if record.get("center_lon") is not None else "",
                record["prediction_label"],
                record["severity"],
                record["flood_coverage_pct"],
                record["water_coverage_pct"],
                record["dry_coverage_pct"],
                record["mean_confidence"],
                record.get("affected_area_km2") if record.get("affected_area_km2") is not None else "",
                record.get("permanent_water_area_km2") if record.get("permanent_water_area_km2") is not None else "",
                record.get("total_area_km2") if record.get("total_area_km2") is not None else "",
                record["inference_ms"],
                record["model_name"],
            ]
        )
        return Response(
            content=buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="floodlens_{analysis_id}.csv"'},
        )

    if format == "geojson":
        gj = _load_geojson(record)
        if gj is None:
            raise HTTPException(
                status_code=400,
                detail="This analysis is not georeferenced and has no GeoJSON export.",
            )
        return JSONResponse(
            content=gj,
            media_type="application/geo+json",
            headers={"Content-Disposition": f'attachment; filename="floodlens_{analysis_id}.geojson"'},
        )

    file_map = {
        "mask": out_dir / "mask.png",
        "overlay": out_dir / "overlay.png",
        "heatmap": out_dir / "heatmap.png",
    }
    target = file_map[format]
    if not target.exists():
        raise HTTPException(status_code=404, detail=f"Asset '{format}' not found for analysis.")
    return FileResponse(
        path=str(target),
        media_type="image/png",
        filename=f"floodlens_{analysis_id}_{format}.png",
    )
