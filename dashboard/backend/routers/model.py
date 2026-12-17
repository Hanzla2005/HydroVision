"""Model metadata and genuine evaluation metrics router."""

from __future__ import annotations

from typing import Any
from fastapi import APIRouter

from backend.inference import model_service

router = APIRouter(prefix="/api/model", tags=["Model"])


@router.get("/info")
def get_model_info() -> dict[str, Any]:
    return model_service.get_model_info()
