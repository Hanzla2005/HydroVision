"""Aggregated analytics router computed strictly from stored real predictions and genuine evaluation metrics."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Request

from backend.inference import model_service
from backend.schemas import AnalyticsResponse

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("", response_model=AnalyticsResponse)
def get_analytics(request: Request) -> dict[str, Any]:
    db = request.app.state.db
    _, rows = db.list_analyses(limit=500, offset=0)

    total_analyses = len(rows)
    flooded_rows = [r for r in rows if r["is_flooded"]]
    non_flooded_rows = [r for r in rows if not r["is_flooded"]]
    geo_rows = [r for r in rows if r["georeferenced"]]
    area_rows = [r for r in rows if r.get("affected_area_km2") is not None]

    total_affected_km2 = (
        round(sum(float(r["affected_area_km2"]) for r in area_rows), 3) if area_rows else None
    )
    total_perm_water_km2 = (
        round(
            sum(
                float(r["permanent_water_area_km2"])
                for r in rows
                if r.get("permanent_water_area_km2") is not None
            ),
            3,
        )
        if area_rows
        else None
    )
    avg_confidence = (
        round(sum(float(r["mean_confidence"]) for r in rows) / total_analyses, 4)
        if total_analyses > 0
        else None
    )
    avg_flood_cov = (
        round(sum(float(r["flood_coverage_pct"]) for r in flooded_rows) / len(flooded_rows), 2)
        if flooded_rows
        else 0.0
    )
    avg_inference_ms = (
        round(sum(float(r["inference_ms"]) for r in rows) / total_analyses, 2)
        if total_analyses > 0
        else None
    )

    latest_at = rows[0]["created_at"] if rows else None

    # Flood vs Non-Flooded distribution
    flood_distribution = [
        {"name": "Flooded Regions", "value": len(flooded_rows), "color": "#ef4444"},
        {"name": "Non-Flooded Regions", "value": len(non_flooded_rows), "color": "#10b981"},
    ]

    # Severity breakdown
    severity_order = [
        ("Critical", "#dc2626"),
        ("High", "#ef4444"),
        ("Moderate", "#f97316"),
        ("Low", "#eab308"),
        ("None", "#10b981"),
    ]
    sev_counts = defaultdict(int)
    for r in rows:
        sev_counts[r["severity"]] += 1
    severity_breakdown = [
        {"severity": sev, "count": sev_counts[sev], "color": color}
        for sev, color in severity_order
    ]

    # Regional comparison (ordered by flood coverage descending)
    regional_comparison = [
        {
            "id": r["id"],
            "region": r["region_name"],
            "short_name": r["region_name"].split("—")[0].strip()[:24],
            "country": r.get("country") or "Unspecified",
            "flood_coverage_pct": r["flood_coverage_pct"],
            "water_coverage_pct": r["water_coverage_pct"],
            "affected_area_km2": r.get("affected_area_km2"),
            "mean_confidence": round(r["mean_confidence"] * 100.0, 2),
            "severity": r["severity"],
            "is_flooded": r["is_flooded"],
            "georeferenced": r["georeferenced"],
        }
        for r in sorted(rows, key=lambda x: x["flood_coverage_pct"], reverse=True)[:15]
    ]

    # Aggregate pixel confidence distribution across all stored analyses
    bucket_totals: dict[str, int] = defaultdict(int)
    bucket_order = ["<50%", "50–65%", "65–80%", "80–90%", "90–100%"]
    grand_pixels = 0
    for r in rows:
        for b in r.get("confidence_distribution", []):
            bucket_totals[b["range"]] += int(b["count"])
            grand_pixels += int(b["count"])
    confidence_distribution = [
        {
            "range": label,
            "pixels": bucket_totals[label],
            "percentage": round((bucket_totals[label] / grand_pixels) * 100.0, 2)
            if grand_pixels > 0
            else 0.0,
        }
        for label in bucket_order
    ]

    # Chronological historical series (ordered by acquisition_date or created_at ascending)
    def _sort_key(rec: dict[str, Any]) -> str:
        return rec.get("acquisition_date") or rec["created_at"]

    historical_series = [
        {
            "id": r["id"],
            "timestamp": _sort_key(r),
            "date": _sort_key(r)[:10],
            "region": r["region_name"].split("—")[0].strip()[:22],
            "flood_coverage_pct": r["flood_coverage_pct"],
            "affected_area_km2": r.get("affected_area_km2"),
            "confidence_pct": round(r["mean_confidence"] * 100.0, 2),
            "severity": r["severity"],
        }
        for r in sorted(rows, key=_sort_key)
    ]

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "latest_analysis_at": latest_at,
        "summary": {
            "total_analyzed_regions": total_analyses,
            "flooded_regions": len(flooded_rows),
            "non_flooded_regions": len(non_flooded_rows),
            "georeferenced_regions": len(geo_rows),
            "non_georeferenced_analyses": total_analyses - len(geo_rows),
            "total_affected_area_km2": total_affected_km2,
            "total_permanent_water_km2": total_perm_water_km2,
            "average_confidence": avg_confidence,
            "average_flood_coverage_pct": avg_flood_cov,
            "average_inference_ms": avg_inference_ms,
            "critical_or_high_count": sev_counts["Critical"] + sev_counts["High"],
            "model_status": "Operational" if model_service.loaded else "Offline",
            "model_name": model_service.model_name,
        },
        "flood_distribution": flood_distribution,
        "severity_breakdown": severity_breakdown,
        "regional_comparison": regional_comparison,
        "confidence_distribution": confidence_distribution,
        "historical_series": historical_series,
        "model_evaluation": model_service.eval_metrics,
    }
