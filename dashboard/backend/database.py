"""SQLite persistence layer for FloodLens AI analyses and analytics."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator


class AnalysisDatabase:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS analyses (
                    id TEXT PRIMARY KEY,
                    region_name TEXT NOT NULL,
                    country TEXT,
                    filename TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    sample_id TEXT,
                    created_at TEXT NOT NULL,
                    acquisition_date TEXT,
                    sensor TEXT,
                    georeferenced INTEGER NOT NULL,
                    geo_source TEXT,
                    crs TEXT,
                    center_lat REAL,
                    center_lon REAL,
                    bbox_json TEXT,
                    prediction_label TEXT NOT NULL,
                    is_flooded INTEGER NOT NULL,
                    severity TEXT NOT NULL,
                    flood_threshold REAL NOT NULL,
                    flood_coverage_pct REAL NOT NULL,
                    water_coverage_pct REAL NOT NULL,
                    dry_coverage_pct REAL NOT NULL,
                    mean_confidence REAL NOT NULL,
                    flood_mean_confidence REAL,
                    affected_area_km2 REAL,
                    permanent_water_area_km2 REAL,
                    high_risk_area_km2 REAL,
                    total_area_km2 REAL,
                    image_width INTEGER NOT NULL,
                    image_height INTEGER NOT NULL,
                    pixel_stats_json TEXT NOT NULL,
                    confidence_distribution_json TEXT NOT NULL,
                    detected_classes_json TEXT NOT NULL,
                    original_image_url TEXT NOT NULL,
                    before_image_url TEXT,
                    mask_image_url TEXT NOT NULL,
                    overlay_image_url TEXT NOT NULL,
                    heatmap_image_url TEXT NOT NULL,
                    has_before_pair INTEGER NOT NULL,
                    geojson_path TEXT,
                    inference_ms REAL NOT NULL,
                    model_name TEXT NOT NULL,
                    notes TEXT
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_analyses_created ON analyses(created_at DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_analyses_sample ON analyses(sample_id)")

    def _row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["georeferenced"] = bool(d["georeferenced"])
        d["is_flooded"] = bool(d["is_flooded"])
        d["has_before_pair"] = bool(d["has_before_pair"])
        d["bbox"] = json.loads(d.pop("bbox_json")) if d.get("bbox_json") else None
        d["pixel_stats"] = json.loads(d.pop("pixel_stats_json"))
        d["confidence_distribution"] = json.loads(d.pop("confidence_distribution_json"))
        d["detected_classes"] = json.loads(d.pop("detected_classes_json"))
        return d

    def insert_analysis(self, record: dict[str, Any], geojson_path: str | None = None) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO analyses (
                    id, region_name, country, filename, source_type, sample_id,
                    created_at, acquisition_date, sensor,
                    georeferenced, geo_source, crs, center_lat, center_lon, bbox_json,
                    prediction_label, is_flooded, severity, flood_threshold,
                    flood_coverage_pct, water_coverage_pct, dry_coverage_pct,
                    mean_confidence, flood_mean_confidence,
                    affected_area_km2, permanent_water_area_km2, high_risk_area_km2, total_area_km2,
                    image_width, image_height,
                    pixel_stats_json, confidence_distribution_json, detected_classes_json,
                    original_image_url, before_image_url, mask_image_url, overlay_image_url,
                    heatmap_image_url, has_before_pair, geojson_path,
                    inference_ms, model_name, notes
                ) VALUES (
                    ?, ?, ?, ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?,
                    ?, ?,
                    ?, ?, ?, ?,
                    ?, ?,
                    ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?
                )
                """,
                (
                    record["id"],
                    record["region_name"],
                    record.get("country"),
                    record["filename"],
                    record["source_type"],
                    record.get("sample_id"),
                    record["created_at"],
                    record.get("acquisition_date"),
                    record.get("sensor"),
                    int(record["georeferenced"]),
                    record.get("geo_source"),
                    record.get("crs"),
                    record.get("center_lat"),
                    record.get("center_lon"),
                    json.dumps(record["bbox"]) if record.get("bbox") else None,
                    record["prediction_label"],
                    int(record["is_flooded"]),
                    record["severity"],
                    record["flood_threshold"],
                    record["flood_coverage_pct"],
                    record["water_coverage_pct"],
                    record["dry_coverage_pct"],
                    record["mean_confidence"],
                    record.get("flood_mean_confidence"),
                    record.get("affected_area_km2"),
                    record.get("permanent_water_area_km2"),
                    record.get("high_risk_area_km2"),
                    record.get("total_area_km2"),
                    record["image_width"],
                    record["image_height"],
                    json.dumps(record["pixel_stats"]),
                    json.dumps(record["confidence_distribution"]),
                    json.dumps(record["detected_classes"]),
                    record["original_image_url"],
                    record.get("before_image_url"),
                    record["mask_image_url"],
                    record["overlay_image_url"],
                    record["heatmap_image_url"],
                    int(record["has_before_pair"]),
                    geojson_path,
                    record["inference_ms"],
                    record["model_name"],
                    record.get("notes"),
                ),
            )

    def get_by_id(self, analysis_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM analyses WHERE id = ?", (analysis_id,)).fetchone()
            return self._row_to_dict(row) if row else None

    def list_analyses(
        self,
        search: str | None = None,
        status: str | None = None,  # "flooded" | "non_flooded"
        severity: str | None = None,
        georeferenced: bool | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[int, list[dict[str, Any]]]:
        where: list[str] = []
        params: list[Any] = []

        if search:
            q = f"%{search.strip()}%"
            where.append("(region_name LIKE ? OR country LIKE ? OR filename LIKE ? OR id LIKE ?)")
            params.extend([q, q, q, q])

        if status == "flooded":
            where.append("is_flooded = 1")
        elif status == "non_flooded":
            where.append("is_flooded = 0")

        if severity and severity.lower() != "all":
            where.append("LOWER(severity) = ?")
            params.append(severity.lower())

        if georeferenced is not None:
            where.append("georeferenced = ?")
            params.append(int(georeferenced))

        where_sql = f"WHERE {' AND '.join(where)}" if where else ""
        with self._connect() as conn:
            total = int(
                conn.execute(f"SELECT COUNT(*) FROM analyses {where_sql}", params).fetchone()[0]
            )
            rows = conn.execute(
                f"SELECT * FROM analyses {where_sql} ORDER BY created_at DESC LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
            return total, [self._row_to_dict(r) for r in rows]

    def count_all(self) -> int:
        with self._connect() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM analyses").fetchone()[0])

    def has_sample_id(self, sample_id: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM analyses WHERE sample_id = ? LIMIT 1", (sample_id,)
            ).fetchone()
            return row is not None

    def delete_by_id(self, analysis_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM analyses WHERE id = ?", (analysis_id,))
            return cur.rowcount > 0
