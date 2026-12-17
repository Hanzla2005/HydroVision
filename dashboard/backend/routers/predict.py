"""Prediction and sample dataset routers."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile

from backend.config import settings
from backend.inference import model_service
from backend.schemas import AnalysisDetailResponse, SampleInfo

router = APIRouter(prefix="/api", tags=["Prediction"])

ALLOWED_EXTENSIONS = {".tif", ".tiff", ".png", ".jpg", ".jpeg", ".webp"}


def _load_manifest() -> list[dict[str, Any]]:
    manifest_path = settings.SAMPLES_DIR / "manifest.json"
    if not manifest_path.exists():
        return []
    return json.loads(manifest_path.read_text(encoding="utf-8"))


async def _save_upload(upload: UploadFile, prefix: str) -> tuple[Path, str]:
    orig_name = Path(upload.filename or "image.png").name
    ext = Path(orig_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format '{ext}'. Supported formats: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    data = await upload.read()
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_MB} MB.",
        )

    safe_path = settings.UPLOADS_DIR / f"{prefix}_{uuid.uuid4().hex[:8]}{ext}"
    safe_path.write_bytes(data)
    return safe_path, orig_name


@router.get("/samples", response_model=list[SampleInfo])
def list_samples() -> list[SampleInfo]:
    manifest = _load_manifest()
    items = []
    for entry in manifest:
        items.append(
            SampleInfo(
                sample_id=entry["sample_id"],
                region_name=entry["region_name"],
                country=entry["country"],
                biome=entry["biome"],
                description=entry["description"],
                acquisition_date=entry["acquisition_date"],
                sensor=entry["sensor"],
                georeferenced=entry["georeferenced"],
                crs=entry.get("crs"),
                bbox=entry.get("bbox"),
                center_lat=entry.get("center_lat"),
                center_lon=entry.get("center_lon"),
                filename=entry["filename"],
                before_filename=entry.get("before_filename"),
                preview_url=f"/media/samples/{entry['preview_filename']}",
                has_before_pair=bool(entry.get("has_before_pair")),
                width=int(entry["width"]),
                height=int(entry["height"]),
            )
        )
    return items


@router.post("/predict", response_model=AnalysisDetailResponse)
async def predict_upload(
    request: Request,
    file: UploadFile = File(..., description="Primary satellite or aerial image (GeoTIFF, PNG, JPEG, WebP)"),
    before_file: UploadFile | None = File(None, description="Optional paired pre-flood reference image"),
    region_name: str | None = Form(None),
    country: str | None = Form(None),
    flood_threshold: float = Form(0.50),
    latitude: float | None = Form(None),
    longitude: float | None = Form(None),
    min_lon: float | None = Form(None),
    min_lat: float | None = Form(None),
    max_lon: float | None = Form(None),
    max_lat: float | None = Form(None),
    notes: str | None = Form(None),
) -> dict[str, Any]:
    if not model_service.loaded:
        raise HTTPException(status_code=503, detail="AI model is not loaded on the server.")

    saved_path, orig_name = await _save_upload(file, "primary")
    saved_before: Path | None = None
    if before_file is not None and before_file.filename:
        saved_before, _ = await _save_upload(before_file, "before")

    explicit_bbox = None
    if all(v is not None for v in (min_lon, min_lat, max_lon, max_lat)):
        explicit_bbox = (float(min_lon), float(min_lat), float(max_lon), float(max_lat))  # type: ignore[arg-type]

    try:
        result = model_service.run_inference(
            saved_path,
            request.app.state.db,
            display_filename=orig_name,
            region_name=region_name,
            country=country,
            source_type="upload",
            before_image_path=saved_before,
            explicit_bbox=explicit_bbox,
            explicit_lat=latitude,
            explicit_lon=longitude,
            flood_threshold=flood_threshold,
            notes=notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid image file: {exc}") from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Inference failed: {exc}") from exc

    return result


@router.post("/predict/sample/{sample_id}", response_model=AnalysisDetailResponse)
def predict_sample(
    sample_id: str,
    request: Request,
    flood_threshold: float = Query(0.50, ge=0.15, le=0.95),
) -> dict[str, Any]:
    if not model_service.loaded:
        raise HTTPException(status_code=503, detail="AI model is not loaded on the server.")

    manifest = _load_manifest()
    sample = next((m for m in manifest if m["sample_id"] == sample_id), None)
    if sample is None:
        raise HTTPException(status_code=404, detail=f"Sample '{sample_id}' not found.")

    img_path = settings.SAMPLES_DIR / sample["filename"]
    if not img_path.exists():
        raise HTTPException(status_code=404, detail=f"Sample file '{sample['filename']}' missing on disk.")

    before_path = (
        settings.SAMPLES_DIR / sample["before_filename"]
        if sample.get("before_filename")
        else None
    )

    result = model_service.run_inference(
        img_path,
        request.app.state.db,
        display_filename=sample["filename"],
        region_name=sample["region_name"],
        country=sample["country"],
        source_type="sample",
        sample_id=sample_id,
        before_image_path=before_path,
        acquisition_date=sample.get("acquisition_date"),
        sensor=sample.get("sensor"),
        flood_threshold=flood_threshold,
        notes=sample.get("description"),
    )
    return result
