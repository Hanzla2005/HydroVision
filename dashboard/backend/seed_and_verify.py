"""Seed curated samples via real model inference and validate end-to-end backend logic."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config import settings
from backend.database import AnalysisDatabase
from backend.inference import model_service


def main() -> None:
    db = AnalysisDatabase(settings.DB_PATH)
    model_service.load()
    assert model_service.loaded, "Model failed to load!"

    manifest = json.loads((settings.SAMPLES_DIR / "manifest.json").read_text(encoding="utf-8"))
    if db.count_all() == 0:
        for entry in manifest:
            img_path = settings.SAMPLES_DIR / entry["filename"]
            before_path = (
                settings.SAMPLES_DIR / entry["before_filename"]
                if entry.get("before_filename")
                else None
            )
            res = model_service.run_inference(
                img_path,
                db,
                display_filename=entry["filename"],
                region_name=entry["region_name"],
                country=entry["country"],
                source_type="sample",
                sample_id=entry["sample_id"],
                before_image_path=before_path,
                acquisition_date=entry.get("acquisition_date"),
                sensor=entry.get("sensor"),
                notes=entry.get("description"),
            )
            gj = res.get("geojson")
            n_feats = len(gj["features"]) if gj else 0
            print(
                f"[OK] {entry['sample_id']:<24} | {res['prediction_label']:<11} | "
                f"sev={res['severity']:<8} | flood={res['flood_coverage_pct']:5.2f}% | "
                f"water={res['water_coverage_pct']:5.2f}% | conf={res['mean_confidence']*100:5.1f}% | "
                f"geo={str(res['georeferenced']):<5} | area={str(res['affected_area_km2']):<7} km2 | "
                f"geojson_feats={n_feats} | {res['inference_ms']:.1f}ms"
            )

    total, rows = db.list_analyses(limit=100)
    assert total >= 7, f"Expected >=7 seeded analyses, got {total}"

    # Verify non-georeferenced sample has strictly null coordinates/area
    non_geo = [r for r in rows if r["sample_id"] == "aerial_street_no_geo"]
    assert len(non_geo) == 1
    assert non_geo[0]["georeferenced"] is False
    assert non_geo[0]["center_lat"] is None
    assert non_geo[0]["affected_area_km2"] is None

    # Verify arid control sample predicted Non-Flooded
    dry = [r for r in rows if r["sample_id"] == "tarbela_upper_control"]
    assert len(dry) == 1
    assert dry[0]["is_flooded"] is False
    assert dry[0]["severity"] == "None"

    # Verify flooded GeoTIFF samples produced valid coordinates, area, and GeoJSON
    flooded_geo = [r for r in rows if r["georeferenced"] and r["is_flooded"]]
    assert len(flooded_geo) >= 5, f"Expected >=5 flooded georeferenced samples, got {len(flooded_geo)}"
    for fg in flooded_geo:
        assert fg["affected_area_km2"] is not None and fg["affected_area_km2"] > 0
        assert fg["center_lat"] is not None and fg["center_lon"] is not None
        assert Path(fg["geojson_path"]).exists()

    print(f"\nALL BACKEND ML + GEOSPATIAL VERIFICATIONS PASSED ({total} stored real analyses)!")


if __name__ == "__main__":
    main()
