"""Indus Basin 21-point hydrological network and flow-tracing endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from backend.basin_network import get_basin_network_payload, trace_station_flow

router = APIRouter(prefix="/api/network", tags=["Basin Network"])


@router.get("")
def get_network() -> dict[str, Any]:
    return get_basin_network_payload()


@router.get("/trace/{station_id}")
def get_station_trace(station_id: str) -> dict[str, Any]:
    try:
        return trace_station_flow(station_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
