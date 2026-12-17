"""Model Lab router: live experiment testing and trained checkpoint attachment."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from backend.model_lab import model_lab

router = APIRouter(prefix="/api/models", tags=["Model Lab"])


class Exp1TestRequest(BaseModel):
    station_id: str
    parameter: str = "downstream_discharge"
    origin_date: str


class Exp2TestRequest(BaseModel):
    station_id: str
    origin_date: str


class Exp3TestRequest(BaseModel):
    reservoir_id: str
    month: str | None = None
    custom_indices: dict[str, float] | None = None


@router.get("/registry")
def get_model_registry() -> dict[str, Any]:
    return {
        "attached_models": model_lab.list_attached_models(),
        "runtime_capabilities": model_lab.get_runtime_capabilities(),
    }


@router.get("/guide")
def get_model_guide() -> dict[str, Any]:
    return model_lab.get_attachment_guide()


@router.post("/upload")
async def upload_model_checkpoint(
    file: UploadFile = File(...),
    experiment: str = Form(...),
    model_name: str = Form(...),
    station_id: str = Form("all"),
    configuration: str = Form("C1"),
    parameter: str = Form("auto"),
    notes: str = Form(""),
) -> dict[str, Any]:
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded checkpoint file is empty.")
    try:
        return model_lab.save_uploaded_model(
            experiment=experiment,
            filename=file.filename or "checkpoint.joblib",
            content=content,
            model_name=model_name,
            station_id=station_id,
            configuration=configuration,
            parameter=parameter,
            notes=notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{model_id}")
def remove_attached_model(model_id: str) -> dict[str, Any]:
    deleted = model_lab.delete_attached_model(model_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Attached model '{model_id}' not found.")
    return {"deleted": True, "id": model_id}


@router.post("/test/exp1")
def run_exp1_live_test(body: Exp1TestRequest) -> dict[str, Any]:
    try:
        return model_lab.test_exp1(
            station_id=body.station_id,
            parameter=body.parameter,
            origin_date=body.origin_date,
        )
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/test/exp2")
def run_exp2_live_test(body: Exp2TestRequest) -> dict[str, Any]:
    try:
        return model_lab.test_exp2(
            station_id=body.station_id,
            origin_date=body.origin_date,
        )
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/test/exp3")
def run_exp3_live_test(body: Exp3TestRequest) -> dict[str, Any]:
    try:
        return model_lab.test_exp3(
            reservoir_id=body.reservoir_id,
            month=body.month,
            custom_indices=body.custom_indices,
        )
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
