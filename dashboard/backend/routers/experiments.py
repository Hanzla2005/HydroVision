"""Real HydroVision Experiments API router (Experiments 1, 2, and 3)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from backend.config import settings
from backend.experiments_service import experiments_service

router = APIRouter(prefix="/api/experiments", tags=["Experiments"])


@router.get("/overview")
def get_experiments_overview() -> dict[str, Any]:
    return experiments_service.get_overview()


@router.get("/exp1")
def get_exp1(
    configuration: str | None = Query(None, description="C1, C2, C3, or C4"),
    country: str | None = Query(None, description="Pakistan or India"),
    parameter: str | None = Query(
        None, description="upstream_discharge, downstream_discharge, or water_level"
    ),
    split: str = Query("test", pattern="^(test|validation|all)$"),
    horizon: int | None = Query(None, description="3, 7, or 21"),
) -> dict[str, Any]:
    return experiments_service.get_exp1_reservoir(
        configuration=configuration,
        country=country,
        parameter=parameter,
        split=split,
        horizon=horizon,
    )


@router.get("/exp1/report.pdf")
def download_exp1_report() -> FileResponse:
    pdf_path = settings.EXPERIMENTS_DIR / "exp1_reservoir" / "HydroVision_Phase_2_Experiment_Report.pdf"
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="Phase 2 experiment PDF report not found.")
    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        filename="HydroVision_Phase_2_Experiment_Report.pdf",
    )


@router.get("/exp2")
def get_exp2(
    configuration: str | None = Query(None, description="1 Standard, 2 Monsoon, 3 Upstream, 4 Flood"),
    horizon: int | None = Query(None, description="3, 7, or 21"),
    station_id: str | None = Query(None),
) -> dict[str, Any]:
    return experiments_service.get_exp2_weather(
        configuration=configuration,
        horizon=horizon,
        station_id=station_id,
    )


@router.get("/exp3")
def get_exp3(
    reservoir_id: str | None = Query(None, description="Storage reservoir id (e.g. tarbela, mangla)"),
) -> dict[str, Any]:
    return experiments_service.get_exp3_satellite(reservoir_id=reservoir_id)
