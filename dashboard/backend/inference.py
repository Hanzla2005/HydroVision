"""Singleton inference service for FloodLens AI.

Supports both the PyTorch FloodUNet checkpoint (when torch & floodlens_unet.pt are present)
and the trained NumPy/SciPy FloodSpectralNet checkpoint (floodlens_spectral_net.npz).
Loaded once at startup and reused across all requests.
"""

from __future__ import annotations

import json
import logging
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
from scipy.ndimage import zoom

from backend.config import PROJECT_ROOT, settings
from backend.database import AnalysisDatabase
from backend.geospatial import build_prediction_geojson, resolve_geospatial_metadata

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.features import CLASS_LABELS, CLASS_NAMES, FEATURE_NAMES, extract_spectral_features
from ml.spectral_net import FloodSpectralNet

try:
    import tifffile  # type: ignore[import-not-found]
except ImportError:
    tifffile = None  # type: ignore[assignment]

try:
    import torch  # type: ignore[import-not-found]
    import torch.nn.functional as F  # type: ignore[import-not-found]
    from ml.model import FloodUNet
except ImportError:
    torch = None  # type: ignore[assignment]
    F = None  # type: ignore[assignment]
    FloodUNet = None  # type: ignore[assignment]

logger = logging.getLogger("floodlens.inference")

# Visual convention RGB tuples matching UI legend & map styling
COLOR_NON_FLOODED = np.array([16, 185, 129], dtype=np.uint8)      # Emerald green
COLOR_PERMANENT_WATER = np.array([59, 130, 246], dtype=np.uint8)  # Blue
COLOR_MODERATE_RISK = np.array([234, 179, 8], dtype=np.uint8)     # Yellow
COLOR_HIGH_RISK = np.array([249, 115, 22], dtype=np.uint8)        # Orange
COLOR_FLOODED = np.array([239, 68, 68], dtype=np.uint8)           # Red


def load_rgb_image(file_path: Path) -> np.ndarray:
    """Load TIFF/GeoTIFF/PNG/JPEG/WebP image as uint8 RGB array (H, W, 3)."""
    suffix = file_path.suffix.lower()
    if suffix in (".tif", ".tiff") and tifffile is not None:
        arr = tifffile.imread(str(file_path))
        if arr.ndim == 2:
            arr = np.stack([arr, arr, arr], axis=-1)
        elif arr.ndim == 3:
            if arr.shape[0] in (3, 4, 6, 8, 12, 13) and arr.shape[2] > 16:
                arr = np.transpose(arr, (1, 2, 0))
            arr = arr[..., :3]
        else:
            raise ValueError(f"Unsupported TIFF array dimensions: {arr.shape}")

        if arr.dtype != np.uint8:
            arr_f = arr.astype(np.float32)
            lo = float(np.percentile(arr_f, 1))
            hi = float(np.percentile(arr_f, 99))
            if hi > lo:
                arr_f = (arr_f - lo) / (hi - lo)
            else:
                arr_f = np.clip(arr_f / max(float(arr_f.max()), 1.0), 0.0, 1.0)
            arr = np.clip(arr_f * 255.0, 0, 255).astype(np.uint8)
        return arr

    with Image.open(file_path) as img:
        return np.asarray(img.convert("RGB"), dtype=np.uint8)


def classify_severity(flood_coverage_pct: float, affected_area_km2: float | None) -> str:
    """Deterministic severity classification based on genuine model flood extent."""
    if flood_coverage_pct < 1.5:
        return "None"
    if flood_coverage_pct >= 30.0 or (affected_area_km2 is not None and affected_area_km2 >= 55.0):
        return "Critical"
    if flood_coverage_pct >= 16.0 or (affected_area_km2 is not None and affected_area_km2 >= 25.0):
        return "High"
    if flood_coverage_pct >= 6.0 or (affected_area_km2 is not None and affected_area_km2 >= 8.0):
        return "Moderate"
    return "Low"


def render_probability_heatmap(p_flood: np.ndarray) -> np.ndarray:
    """Render continuous flood probability [0, 1] into a crisp RGB perceptual heatmap."""
    p = np.clip(p_flood.astype(np.float32), 0.0, 1.0)
    stops = np.array([0.0, 0.20, 0.45, 0.70, 1.0], dtype=np.float32)
    colors = np.array(
        [
            [11, 20, 38],     # 0.00: deep slate-navy
            [14, 116, 144],   # 0.20: dark cyan
            [234, 179, 8],    # 0.45: yellow
            [249, 115, 22],   # 0.70: orange
            [220, 38, 38],    # 1.00: crimson red
        ],
        dtype=np.float32,
    )
    out = np.zeros((*p.shape, 3), dtype=np.float32)
    for c in range(3):
        out[..., c] = np.interp(p, stops, colors[:, c])
    return np.clip(out, 0, 255).astype(np.uint8)


class FloodModelService:
    """Singleton managing the trained flood segmentation model and inference workflow."""

    def __init__(self) -> None:
        self.backend_kind: str = "none"  # "pytorch" | "spectral_net"
        self.torch_model: Any = None
        self.spectral_model: FloodSpectralNet | None = None
        self.device: str = "cpu"
        self.model_name: str = "FloodSpectralNet-v1.0"
        self.checkpoint_meta: dict[str, Any] = {}
        self.eval_metrics: dict[str, Any] | None = None
        self.loaded: bool = False

    def load(self) -> None:
        """Load trained checkpoint and authentic evaluation metrics once at startup."""
        if self.loaded:
            return

        # 1. Prefer PyTorch FloodUNet if PyTorch and checkpoint exist
        if torch is not None and FloodUNet is not None and settings.MODEL_PATH.exists():
            if torch.backends.mps.is_available():
                dev = torch.device("mps")
            elif torch.cuda.is_available():
                dev = torch.device("cuda")
            else:
                dev = torch.device("cpu")
            ckpt = torch.load(str(settings.MODEL_PATH), map_location="cpu", weights_only=False)
            model = FloodUNet(
                in_channels=int(ckpt.get("in_channels", 6)),
                num_classes=int(ckpt.get("num_classes", 3)),
                base_channels=int(ckpt.get("base_channels", 24)),
            )
            model.load_state_dict(ckpt["state_dict"])
            model.to(dev)
            model.eval()
            self.torch_model = model
            self.backend_kind = "pytorch"
            self.device = str(dev)
            self.model_name = str(ckpt.get("model_name", "FloodUNet-v1.0"))
            self.checkpoint_meta = {
                "model_name": self.model_name,
                "architecture": ckpt.get("architecture", "Residual Squeeze-Excite Multi-Scale U-Net"),
                "in_channels": int(ckpt.get("in_channels", 6)),
                "num_classes": int(ckpt.get("num_classes", 3)),
                "feature_names": ckpt.get("feature_names", FEATURE_NAMES),
                "class_names": ckpt.get("class_names", CLASS_NAMES),
                "class_labels": ckpt.get("class_labels", CLASS_LABELS),
                "trained_at": ckpt.get("trained_at"),
                "best_val_miou": ckpt.get("best_val_miou"),
                "parameter_count": model.count_parameters(),
                "checkpoint_file": str(settings.MODEL_PATH.name),
                "checkpoint_size_mb": round(settings.MODEL_PATH.stat().st_size / (1024 * 1024), 2),
            }
            self.loaded = True

        # 2. Load trained NumPy/SciPy FloodSpectralNet checkpoint
        elif settings.SPECTRAL_MODEL_PATH.exists():
            net, meta = FloodSpectralNet.load(settings.SPECTRAL_MODEL_PATH)
            self.spectral_model = net
            self.backend_kind = "spectral_net"
            self.device = (
                "cpu (Vercel Fluid Compute)"
                if settings.IS_VERCEL
                else "cpu (NumPy/SciPy Vectorized BLAS)"
            )
            self.model_name = str(meta.get("model_name", "FloodSpectralNet-v1.0"))
            self.checkpoint_meta = {
                **meta,
                "in_channels": int(meta.get("in_features", 22)),
                "checkpoint_file": str(settings.SPECTRAL_MODEL_PATH.name),
                "checkpoint_size_mb": round(
                    settings.SPECTRAL_MODEL_PATH.stat().st_size / (1024 * 1024), 3
                ),
            }
            self.loaded = True
        else:
            logger.error("No trained model checkpoint found in ml/artifacts/.")
            self.loaded = False
            return

        if settings.EVAL_METRICS_PATH.exists():
            self.eval_metrics = json.loads(settings.EVAL_METRICS_PATH.read_text(encoding="utf-8"))
        else:
            self.eval_metrics = None

        logger.info("Loaded %s (%s) on %s", self.model_name, self.backend_kind, self.device)

    def get_model_info(self) -> dict[str, Any]:
        framework = (
            f"PyTorch {torch.__version__}"
            if self.backend_kind == "pytorch" and torch is not None
            else f"NumPy {np.__version__} / SciPy Multi-Scale Neural Engine"
        )
        return {
            "loaded": self.loaded,
            "backend": self.backend_kind,
            "device": self.device,
            "framework": framework,
            "supported_input_formats": [".tif", ".tiff", ".png", ".jpg", ".jpeg", ".webp"],
            "geospatial_support": {
                "geotiff_crs": "WGS84 (EPSG:4326) via OGC GeoTIFF tags",
                "exif_gps": "Automatic GPS coordinate extraction when embedded",
                "non_georeferenced_handling": "Analyzed visually with pixel stats; coordinates are never fabricated",
            },
            "legend": [
                {"key": "flooded", "label": "Detected Flooded Area", "color": "#ef4444"},
                {"key": "high_risk", "label": "High-Risk Flood Margin", "color": "#f97316"},
                {"key": "moderate_risk", "label": "Moderate-Risk Margin", "color": "#eab308"},
                {"key": "permanent_water", "label": "Permanent Water Body", "color": "#3b82f6"},
                {"key": "non_flooded", "label": "Non-Flooded Land", "color": "#10b981"},
                {"key": "unknown", "label": "Unknown / Unavailable", "color": "#64748b"},
            ],
            "model": self.checkpoint_meta,
            "evaluation": self.eval_metrics,
        }

    def _predict_probabilities(self, rgb_u8: np.ndarray) -> np.ndarray:
        """Predict 3-class probabilities (3, H, W) matching original image shape."""
        orig_h, orig_w = rgb_u8.shape[:2]
        max_dim = 384
        scale = min(1.0, max_dim / float(max(orig_h, orig_w)))
        infer_h = max(64, int(round((orig_h * scale) / 8.0)) * 8)
        infer_w = max(64, int(round((orig_w * scale) / 8.0)) * 8)

        if (infer_h, infer_w) != (orig_h, orig_w):
            rgb_infer = np.asarray(
                Image.fromarray(rgb_u8).resize((infer_w, infer_h), Image.Resampling.BILINEAR),
                dtype=np.uint8,
            )
        else:
            rgb_infer = rgb_u8

        rgb_f = rgb_infer.astype(np.float32) / 255.0

        if self.backend_kind == "pytorch" and self.torch_model is not None and torch is not None:
            feats = extract_spectral_features(rgb_f)
            x_tensor = torch.from_numpy(feats).unsqueeze(0).to(self.device)
            with torch.no_grad():
                logits = self.torch_model(x_tensor)
                probs_t = F.softmax(logits, dim=1)
                if probs_t.shape[-2:] != (orig_h, orig_w):
                    probs_t = F.interpolate(
                        probs_t, size=(orig_h, orig_w), mode="bilinear", align_corners=False
                    )
                return probs_t.squeeze(0).cpu().numpy()

        assert self.spectral_model is not None
        probs = self.spectral_model.predict_image_probs(rgb_f, smooth_sigma=1.0)
        if probs.shape[1:] != (orig_h, orig_w):
            zy = orig_h / float(probs.shape[1])
            zx = orig_w / float(probs.shape[2])
            resized = np.stack(
                [zoom(probs[c], (zy, zx), order=1) for c in range(3)],
                axis=0,
            ).astype(np.float32)
            resized = np.clip(resized, 0.0, 1.0)
            resized /= np.maximum(resized.sum(axis=0, keepdims=True), 1e-6)
            return resized
        return probs

    def run_inference(
        self,
        image_path: Path,
        db: AnalysisDatabase,
        *,
        display_filename: str | None = None,
        region_name: str | None = None,
        country: str | None = None,
        source_type: str = "upload",
        sample_id: str | None = None,
        before_image_path: Path | None = None,
        acquisition_date: str | None = None,
        sensor: str | None = None,
        explicit_bbox: tuple[float, float, float, float] | None = None,
        explicit_lat: float | None = None,
        explicit_lon: float | None = None,
        flood_threshold: float = 0.50,
        notes: str | None = None,
        created_at_override: str | None = None,
        analysis_id_override: str | None = None,
    ) -> dict[str, Any]:
        """Run end-to-end model inference, save outputs, persist to SQLite, and return record."""
        if not self.loaded:
            raise RuntimeError("Flood model is not loaded. Run training script first.")

        t0 = time.perf_counter()
        rgb_u8 = load_rgb_image(image_path)
        orig_h, orig_w = rgb_u8.shape[:2]

        geo = resolve_geospatial_metadata(
            image_path,
            width=orig_w,
            height=orig_h,
            explicit_bbox=explicit_bbox,
            explicit_lat=explicit_lat,
            explicit_lon=explicit_lon,
        )

        probs = self._predict_probabilities(rgb_u8)
        p_flood = probs[2]
        argmax_cls = probs.argmax(axis=0)
        max_prob = probs.max(axis=0)

        thresh = float(np.clip(flood_threshold, 0.15, 0.95))
        high_risk_thresh = max(0.28, thresh - 0.18)
        mod_risk_thresh = 0.15

        flood_mask = p_flood >= thresh
        perm_water_mask = (argmax_cls == 1) & (~flood_mask)
        high_risk_mask = (~flood_mask) & (~perm_water_mask) & (p_flood >= high_risk_thresh)
        mod_risk_mask = (
            (~flood_mask) & (~perm_water_mask) & (~high_risk_mask) & (p_flood >= mod_risk_thresh)
        )
        non_flooded_mask = ~(flood_mask | perm_water_mask | high_risk_mask | mod_risk_mask)

        total_px = int(orig_h * orig_w)
        flooded_px = int(flood_mask.sum())
        water_px = int(perm_water_mask.sum())
        high_risk_px = int(high_risk_mask.sum())
        mod_risk_px = int(mod_risk_mask.sum())
        non_flooded_px = int(non_flooded_mask.sum())

        flood_pct = round((flooded_px / total_px) * 100.0, 2)
        water_pct = round((water_px / total_px) * 100.0, 2)
        high_risk_pct = round((high_risk_px / total_px) * 100.0, 2)
        mod_risk_pct = round((mod_risk_px / total_px) * 100.0, 2)
        non_flooded_pct = round((non_flooded_px / total_px) * 100.0, 2)

        mean_conf = round(float(max_prob.mean()), 4)
        flood_mean_conf = round(float(p_flood[flood_mask].mean()), 4) if flooded_px > 0 else None
        max_flood_prob = round(float(p_flood.max()), 4)

        is_flooded = flood_pct >= 1.5
        prediction_label = "Flooded" if is_flooded else "Non-Flooded"

        affected_area_km2 = None
        perm_water_area_km2 = None
        high_risk_area_km2 = None
        if geo.pixel_area_m2 is not None and geo.total_area_km2 is not None:
            affected_area_km2 = round((flooded_px * geo.pixel_area_m2) / 1_000_000.0, 3)
            perm_water_area_km2 = round((water_px * geo.pixel_area_m2) / 1_000_000.0, 3)
            high_risk_area_km2 = round((high_risk_px * geo.pixel_area_m2) / 1_000_000.0, 3)

        severity = classify_severity(flood_pct, affected_area_km2)

        edges = [0.0, 0.5, 0.65, 0.8, 0.9, 1.0001]
        labels_bins = ["<50%", "50–65%", "65–80%", "80–90%", "90–100%"]
        hist_counts, _ = np.histogram(max_prob.reshape(-1), bins=edges)
        conf_dist = [
            {
                "range": labels_bins[i],
                "count": int(hist_counts[i]),
                "percentage": round(float(hist_counts[i]) / total_px * 100.0, 2),
            }
            for i in range(len(labels_bins))
        ]

        detected_classes: list[str] = []
        if flooded_px > 0 and is_flooded:
            detected_classes.append("Detected Flood Inundation")
        if high_risk_px > total_px * 0.005:
            detected_classes.append("High-Risk Flood Margin")
        if mod_risk_px > total_px * 0.005:
            detected_classes.append("Moderate-Risk Margin")
        if water_px > total_px * 0.005:
            detected_classes.append("Permanent Water Body")
        if non_flooded_px > 0:
            detected_classes.append("Non-Flooded Land")

        analysis_id = analysis_id_override or f"fl-{uuid.uuid4().hex[:10]}"
        out_dir = settings.OUTPUTS_DIR / analysis_id
        out_dir.mkdir(parents=True, exist_ok=True)

        Image.fromarray(rgb_u8).save(out_dir / "original.png")

        before_url = None
        if before_image_path is not None and before_image_path.exists():
            before_rgb = load_rgb_image(before_image_path)
            if before_rgb.shape[:2] != (orig_h, orig_w):
                before_rgb = np.asarray(
                    Image.fromarray(before_rgb).resize((orig_w, orig_h), Image.Resampling.BILINEAR),
                    dtype=np.uint8,
                )
            Image.fromarray(before_rgb).save(out_dir / "before.png")
            before_url = f"/media/outputs/{analysis_id}/before.png"

        mask_rgb = np.zeros((orig_h, orig_w, 3), dtype=np.uint8)
        mask_rgb[non_flooded_mask] = COLOR_NON_FLOODED
        mask_rgb[mod_risk_mask] = COLOR_MODERATE_RISK
        mask_rgb[high_risk_mask] = COLOR_HIGH_RISK
        mask_rgb[perm_water_mask] = COLOR_PERMANENT_WATER
        mask_rgb[flood_mask] = COLOR_FLOODED
        Image.fromarray(mask_rgb).save(out_dir / "mask.png")

        overlay_rgba = np.zeros((orig_h, orig_w, 4), dtype=np.uint8)
        overlay_rgba[mod_risk_mask, :3] = COLOR_MODERATE_RISK
        overlay_rgba[mod_risk_mask, 3] = 145
        overlay_rgba[high_risk_mask, :3] = COLOR_HIGH_RISK
        overlay_rgba[high_risk_mask, 3] = 180
        overlay_rgba[perm_water_mask, :3] = COLOR_PERMANENT_WATER
        overlay_rgba[perm_water_mask, 3] = 175
        overlay_rgba[flood_mask, :3] = COLOR_FLOODED
        overlay_rgba[flood_mask, 3] = 210
        Image.fromarray(overlay_rgba, mode="RGBA").save(out_dir / "overlay.png")

        heatmap_rgb = render_probability_heatmap(p_flood)
        Image.fromarray(heatmap_rgb).save(out_dir / "heatmap.png")

        created_at = created_at_override or datetime.now(timezone.utc).isoformat()
        clean_filename = display_filename or image_path.name
        clean_region = (region_name or "").strip() or Path(clean_filename).stem.replace("_", " ").title()

        geojson_path_str = None
        geojson_obj = None
        if geo.georeferenced:
            props = {
                "analysis_id": analysis_id,
                "region_name": clean_region,
                "country": country,
                "prediction_label": prediction_label,
                "is_flooded": is_flooded,
                "severity": severity,
                "flood_coverage_pct": flood_pct,
                "water_coverage_pct": water_pct,
                "mean_confidence": mean_conf,
                "affected_area_km2": affected_area_km2,
                "permanent_water_area_km2": perm_water_area_km2,
                "center_lat": geo.center_lat,
                "center_lon": geo.center_lon,
                "created_at": created_at,
                "acquisition_date": acquisition_date,
            }
            geojson_obj = build_prediction_geojson(
                flood_mask=flood_mask,
                permanent_water_mask=perm_water_mask,
                high_risk_mask=high_risk_mask,
                moderate_risk_mask=mod_risk_mask,
                geo=geo,
                analysis_props=props,
            )
            if geojson_obj is not None:
                gj_path = out_dir / "prediction.geojson"
                gj_path.write_text(json.dumps(geojson_obj), encoding="utf-8")
                geojson_path_str = str(gj_path)

        inference_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        record: dict[str, Any] = {
            "id": analysis_id,
            "region_name": clean_region,
            "country": country,
            "filename": clean_filename,
            "source_type": source_type,
            "sample_id": sample_id,
            "created_at": created_at,
            "acquisition_date": acquisition_date,
            "sensor": sensor or ("GeoTIFF Satellite Raster" if geo.geo_source == "geotiff" else "Uploaded Optical Imagery"),
            "georeferenced": geo.georeferenced,
            "geo_source": geo.geo_source,
            "crs": geo.crs,
            "center_lat": geo.center_lat,
            "center_lon": geo.center_lon,
            "bbox": list(geo.bbox) if geo.bbox else None,
            "prediction_label": prediction_label,
            "is_flooded": is_flooded,
            "severity": severity,
            "flood_threshold": thresh,
            "flood_coverage_pct": flood_pct,
            "water_coverage_pct": water_pct,
            "dry_coverage_pct": non_flooded_pct,
            "mean_confidence": mean_conf,
            "flood_mean_confidence": flood_mean_conf,
            "affected_area_km2": affected_area_km2,
            "permanent_water_area_km2": perm_water_area_km2,
            "high_risk_area_km2": high_risk_area_km2,
            "total_area_km2": geo.total_area_km2,
            "image_width": orig_w,
            "image_height": orig_h,
            "pixel_stats": {
                "total_pixels": total_px,
                "flooded_pixels": flooded_px,
                "permanent_water_pixels": water_px,
                "high_risk_pixels": high_risk_px,
                "moderate_risk_pixels": mod_risk_px,
                "non_flooded_pixels": non_flooded_px,
                "flood_coverage_pct": flood_pct,
                "permanent_water_pct": water_pct,
                "high_risk_pct": high_risk_pct,
                "moderate_risk_pct": mod_risk_pct,
                "non_flooded_pct": non_flooded_pct,
                "mean_confidence": mean_conf,
                "flood_mean_confidence": flood_mean_conf,
                "max_flood_probability": max_flood_prob,
            },
            "confidence_distribution": conf_dist,
            "detected_classes": detected_classes,
            "original_image_url": f"/media/outputs/{analysis_id}/original.png",
            "before_image_url": before_url,
            "mask_image_url": f"/media/outputs/{analysis_id}/mask.png",
            "overlay_image_url": f"/media/outputs/{analysis_id}/overlay.png",
            "heatmap_image_url": f"/media/outputs/{analysis_id}/heatmap.png",
            "has_before_pair": before_url is not None,
            "inference_ms": inference_ms,
            "model_name": self.model_name,
            "notes": notes,
        }

        db.insert_analysis(record, geojson_path=geojson_path_str)
        return {**record, "geojson": geojson_obj}


model_service = FloodModelService()
