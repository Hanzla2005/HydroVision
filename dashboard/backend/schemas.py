"""Pydantic schemas for FloodLens AI REST API."""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    model_loaded: bool
    model_name: str | None = None
    device: str | None = None
    total_analyses: int
    google_maps_configured: bool
    timestamp: str


class SampleInfo(BaseModel):
    sample_id: str
    region_name: str
    country: str
    biome: str
    description: str
    acquisition_date: str
    sensor: str
    georeferenced: bool
    crs: str | None = None
    bbox: list[float] | None = None
    center_lat: float | None = None
    center_lon: float | None = None
    filename: str
    before_filename: str | None = None
    preview_url: str
    has_before_pair: bool
    width: int
    height: int


class PixelStats(BaseModel):
    total_pixels: int
    flooded_pixels: int
    permanent_water_pixels: int
    high_risk_pixels: int
    moderate_risk_pixels: int
    non_flooded_pixels: int
    flood_coverage_pct: float
    permanent_water_pct: float
    high_risk_pct: float
    moderate_risk_pct: float
    non_flooded_pct: float
    mean_confidence: float
    flood_mean_confidence: float | None = None
    max_flood_probability: float


class ConfidenceBin(BaseModel):
    range: str
    count: int
    percentage: float


class AnalysisRecord(BaseModel):
    id: str
    region_name: str
    country: str | None = None
    filename: str
    source_type: str  # "sample" | "upload"
    sample_id: str | None = None
    created_at: str
    acquisition_date: str | None = None
    sensor: str | None = None

    # Geospatial metadata (strictly null/false when unavailable)
    georeferenced: bool
    geo_source: str | None = None  # "geotiff" | "exif_gps" | "user_provided" | None
    crs: str | None = None
    center_lat: float | None = None
    center_lon: float | None = None
    bbox: list[float] | None = None  # [min_lon, min_lat, max_lon, max_lat]

    # Model prediction outputs
    prediction_label: str  # "Flooded" | "Non-Flooded"
    is_flooded: bool
    severity: str  # "None" | "Low" | "Moderate" | "High" | "Critical"
    flood_threshold: float
    flood_coverage_pct: float
    water_coverage_pct: float
    dry_coverage_pct: float
    mean_confidence: float
    flood_mean_confidence: float | None = None

    # Geographic area (strictly null when not georeferenced with bounds)
    affected_area_km2: float | None = None
    permanent_water_area_km2: float | None = None
    high_risk_area_km2: float | None = None
    total_area_km2: float | None = None

    # Detailed distributions & metrics
    image_width: int
    image_height: int
    pixel_stats: PixelStats
    confidence_distribution: list[ConfidenceBin]
    detected_classes: list[str]

    # Rendered asset URLs
    original_image_url: str
    before_image_url: str | None = None
    mask_image_url: str
    overlay_image_url: str
    heatmap_image_url: str
    has_before_pair: bool

    # Inference metadata
    inference_ms: float
    model_name: str
    notes: str | None = None


class AnalysisDetailResponse(AnalysisRecord):
    geojson: dict[str, Any] | None = None


class AnalysisListResponse(BaseModel):
    total: int
    items: list[AnalysisRecord]


class GeospatialResponse(BaseModel):
    type: str = "FeatureCollection"
    generated_at: str
    latest_analysis_at: str | None = None
    data_mode_notice: str = (
        "Displays verified predictions from analyzed satellite/aerial imagery. "
        "Not a live continuous satellite telemetry stream."
    )
    total_georeferenced_regions: int
    total_non_georeferenced_analyses: int
    bounds: list[float] | None = None  # [min_lon, min_lat, max_lon, max_lat]
    regions: list[AnalysisRecord]
    features: list[dict[str, Any]] = Field(default_factory=list)


class AnalyticsResponse(BaseModel):
    generated_at: str
    latest_analysis_at: str | None = None
    summary: dict[str, Any]
    flood_distribution: list[dict[str, Any]]
    severity_breakdown: list[dict[str, Any]]
    regional_comparison: list[dict[str, Any]]
    confidence_distribution: list[dict[str, Any]]
    historical_series: list[dict[str, Any]]
    model_evaluation: dict[str, Any] | None = None
