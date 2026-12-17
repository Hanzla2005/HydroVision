"""Geospatial metadata extraction, geodesic area computation, and GeoJSON polygonization.

Strictly honors real geographic metadata:
- Reads authentic OGC GeoTIFF tags (ModelPixelScaleTag, ModelTiepointTag, ModelTransformationTag).
- Reads EXIF GPS coordinates from JPEG/TIFF images if present.
- Extracts crisp WGS84 GeoJSON polygons from real predicted masks via contourpy or scikit-image.
- Never fabricates coordinates for non-georeferenced images.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import ExifTags, Image
from scipy.ndimage import label as nd_label

try:
    import tifffile  # type: ignore[import-not-found]
except ImportError:
    tifffile = None  # type: ignore[assignment]

try:
    from contourpy import contour_generator  # type: ignore[import-not-found]
except ImportError:
    contour_generator = None  # type: ignore[assignment]

try:
    from skimage.measure import find_contours as sk_find_contours  # type: ignore[import-not-found]
except ImportError:
    sk_find_contours = None  # type: ignore[assignment]


@dataclass
class GeoMetadata:
    georeferenced: bool
    geo_source: str | None = None  # "geotiff" | "exif_gps" | "user_provided" | None
    crs: str | None = None
    bbox: tuple[float, float, float, float] | None = None  # (min_lon, min_lat, max_lon, max_lat)
    center_lat: float | None = None
    center_lon: float | None = None
    pixel_area_m2: float | None = None
    total_area_km2: float | None = None


def compute_geodesic_area_km2(
    bbox: tuple[float, float, float, float],
    width: int,
    height: int,
) -> tuple[float, float]:
    """Compute accurate WGS84 total bounding-box area (km²) and per-pixel area (m²)."""
    min_lon, min_lat, max_lon, max_lat = bbox
    mid_lat_rad = math.radians((min_lat + max_lat) * 0.5)

    m_per_deg_lat = (
        111132.92
        - 559.82 * math.cos(2 * mid_lat_rad)
        + 1.175 * math.cos(4 * mid_lat_rad)
    )
    m_per_deg_lon = (
        111412.84 * math.cos(mid_lat_rad)
        - 93.5 * math.cos(3 * mid_lat_rad)
    )

    width_m = abs(max_lon - min_lon) * max(m_per_deg_lon, 1.0)
    height_m = abs(max_lat - min_lat) * m_per_deg_lat
    total_m2 = width_m * height_m
    pixel_m2 = total_m2 / max(float(width * height), 1.0)
    return round(total_m2 / 1_000_000.0, 4), round(pixel_m2, 3)


def _is_valid_wgs84_bbox(bbox: tuple[float, float, float, float]) -> bool:
    min_lon, min_lat, max_lon, max_lat = bbox
    return (
        -180.0 <= min_lon < max_lon <= 180.0
        and -90.0 <= min_lat < max_lat <= 90.0
        and (max_lon - min_lon) > 1e-6
        and (max_lat - min_lat) > 1e-6
    )


def _geo_from_tags(
    scale: Any | None,
    tie: Any | None,
    mat: Any | None,
    width: int,
    height: int,
) -> GeoMetadata | None:
    if scale is not None and tie is not None and len(scale) >= 2 and len(tie) >= 6:
        sx, sy = float(scale[0]), float(scale[1])
        i, j, _, x0, y0, _ = [float(v) for v in tie[:6]]
        min_lon = x0 - i * sx
        max_lat = y0 + j * sy
        max_lon = min_lon + width * sx
        min_lat = max_lat - height * sy
        bbox = (min_lon, min_lat, max_lon, max_lat)
        if _is_valid_wgs84_bbox(bbox):
            total_km2, px_m2 = compute_geodesic_area_km2(bbox, width, height)
            return GeoMetadata(
                georeferenced=True,
                geo_source="geotiff",
                crs="EPSG:4326",
                bbox=(
                    round(min_lon, 6),
                    round(min_lat, 6),
                    round(max_lon, 6),
                    round(max_lat, 6),
                ),
                center_lat=round((min_lat + max_lat) / 2.0, 6),
                center_lon=round((min_lon + max_lon) / 2.0, 6),
                pixel_area_m2=px_m2,
                total_area_km2=total_km2,
            )

    if mat is not None and len(mat) == 16:
        sx, x0 = float(mat[0]), float(mat[3])
        sy, y0 = float(mat[5]), float(mat[7])
        xs = [x0, x0 + sx * width]
        ys = [y0, y0 + sy * height]
        bbox = (min(xs), min(ys), max(xs), max(ys))
        if _is_valid_wgs84_bbox(bbox):
            total_km2, px_m2 = compute_geodesic_area_km2(bbox, width, height)
            return GeoMetadata(
                georeferenced=True,
                geo_source="geotiff",
                crs="EPSG:4326",
                bbox=(round(bbox[0], 6), round(bbox[1], 6), round(bbox[2], 6), round(bbox[3], 6)),
                center_lat=round((bbox[1] + bbox[3]) / 2.0, 6),
                center_lon=round((bbox[0] + bbox[2]) / 2.0, 6),
                pixel_area_m2=px_m2,
                total_area_km2=total_km2,
            )
    return None


def _extract_geotiff_metadata(file_path: Path, width: int, height: int) -> GeoMetadata | None:
    """Parse OGC GeoTIFF tags via tifffile or Pillow tag_v2."""
    if tifffile is not None:
        try:
            with tifffile.TiffFile(str(file_path)) as tif:
                tags = tif.pages[0].tags
                scale = tags[33550].value if 33550 in tags else None
                tie = tags[33922].value if 33922 in tags else None
                mat = tags[34264].value if 34264 in tags else None
                geo = _geo_from_tags(scale, tie, mat, width, height)
                if geo is not None:
                    return geo
        except Exception:
            pass

    try:
        with Image.open(file_path) as img:
            tag_v2 = getattr(img, "tag_v2", None)
            if tag_v2:
                scale = tag_v2.get(33550)
                tie = tag_v2.get(33922)
                mat = tag_v2.get(34264)
                return _geo_from_tags(scale, tie, mat, width, height)
    except Exception:
        return None
    return None


def _dms_to_dd(dms: Any, ref: str) -> float | None:
    try:
        d, m, s = [float(x) for x in dms]
        dd = d + m / 60.0 + s / 3600.0
        if ref.upper() in ("S", "W"):
            dd = -dd
        return dd
    except Exception:
        return None


def _extract_exif_gps(file_path: Path) -> GeoMetadata | None:
    try:
        with Image.open(file_path) as img:
            exif = img.getexif()
            if not exif:
                return None
            gps_tag_id = next((k for k, v in ExifTags.TAGS.items() if v == "GPSInfo"), None)
            if gps_tag_id is None or gps_tag_id not in exif:
                return None
            gps_ifd = exif.get_ifd(gps_tag_id)
            if not gps_ifd:
                return None
            gps = {ExifTags.GPSTAGS.get(k, k): v for k, v in gps_ifd.items()}
            lat = _dms_to_dd(gps.get("GPSLatitude"), str(gps.get("GPSLatitudeRef", "N")))
            lon = _dms_to_dd(gps.get("GPSLongitude"), str(gps.get("GPSLongitudeRef", "E")))
            if lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180:
                return GeoMetadata(
                    georeferenced=True,
                    geo_source="exif_gps",
                    crs="EPSG:4326",
                    bbox=None,
                    center_lat=round(lat, 6),
                    center_lon=round(lon, 6),
                    pixel_area_m2=None,
                    total_area_km2=None,
                )
    except Exception:
        return None
    return None


def resolve_geospatial_metadata(
    file_path: Path,
    width: int,
    height: int,
    explicit_bbox: tuple[float, float, float, float] | None = None,
    explicit_lat: float | None = None,
    explicit_lon: float | None = None,
) -> GeoMetadata:
    """Resolve authentic geospatial metadata without ever fabricating coordinates."""
    if file_path.suffix.lower() in (".tif", ".tiff"):
        geo = _extract_geotiff_metadata(file_path, width, height)
        if geo is not None:
            return geo

    if explicit_bbox is not None and _is_valid_wgs84_bbox(explicit_bbox):
        total_km2, px_m2 = compute_geodesic_area_km2(explicit_bbox, width, height)
        min_lon, min_lat, max_lon, max_lat = explicit_bbox
        return GeoMetadata(
            georeferenced=True,
            geo_source="user_provided",
            crs="EPSG:4326",
            bbox=(
                round(min_lon, 6),
                round(min_lat, 6),
                round(max_lon, 6),
                round(max_lat, 6),
            ),
            center_lat=round((min_lat + max_lat) / 2.0, 6),
            center_lon=round((min_lon + max_lon) / 2.0, 6),
            pixel_area_m2=px_m2,
            total_area_km2=total_km2,
        )

    exif_geo = _extract_exif_gps(file_path)
    if exif_geo is not None:
        return exif_geo

    if (
        explicit_lat is not None
        and explicit_lon is not None
        and -90.0 <= explicit_lat <= 90.0
        and -180.0 <= explicit_lon <= 180.0
    ):
        return GeoMetadata(
            georeferenced=True,
            geo_source="user_provided",
            crs="EPSG:4326",
            bbox=None,
            center_lat=round(explicit_lat, 6),
            center_lon=round(explicit_lon, 6),
            pixel_area_m2=None,
            total_area_km2=None,
        )

    return GeoMetadata(georeferenced=False)


def _remove_small_components(mask: np.ndarray, min_pixels: int) -> np.ndarray:
    labeled, n = nd_label(mask)
    if n == 0:
        return mask
    counts = np.bincount(labeled.ravel())
    keep = counts >= min_pixels
    keep[0] = False
    return keep[labeled]


def _rdp_simplify(pts: np.ndarray, tol: float) -> np.ndarray:
    """Iterative Ramer-Douglas-Peucker polyline simplification."""
    n = len(pts)
    if n <= 4:
        return pts
    keep = np.zeros(n, dtype=bool)
    keep[0] = True
    keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        start, end = stack.pop()
        if end - start <= 1:
            continue
        p0 = pts[start]
        p1 = pts[end]
        vec = p1 - p0
        seg_len = float(np.hypot(vec[0], vec[1]))
        sub = pts[start + 1 : end]
        if seg_len < 1e-8:
            dists = np.hypot(sub[:, 0] - p0[0], sub[:, 1] - p0[1])
        else:
            cross = np.abs(vec[0] * (p0[1] - sub[:, 1]) - (p0[0] - sub[:, 0]) * vec[1])
            dists = cross / seg_len
        idx_rel = int(np.argmax(dists))
        if float(dists[idx_rel]) > tol:
            split = start + 1 + idx_rel
            keep[split] = True
            stack.append((start, split))
            stack.append((split, end))
    return pts[keep]


def _polygonize_binary_mask(
    mask: np.ndarray,
    bbox: tuple[float, float, float, float],
    min_pixels: int = 28,
    simplify_tol: float = 1.6,
    max_polygons: int = 18,
) -> list[list[list[float]]]:
    """Extract simplified WGS84 GeoJSON polygon rings from a 2D boolean mask."""
    if not np.any(mask):
        return []

    cleaned = _remove_small_components(mask.astype(bool), min_pixels=min_pixels)
    if not np.any(cleaned):
        return []

    height, width = cleaned.shape
    min_lon, min_lat, max_lon, max_lat = bbox

    padded = np.pad(cleaned.astype(np.float32), pad_width=1, mode="constant", constant_values=0.0)

    raw_loops: list[np.ndarray] = []
    if contour_generator is not None:
        cg = contour_generator(z=padded)
        lines = cg.lines(0.5)
        for line in lines:
            # contourpy returns (x=col, y=row)
            arr = np.asarray(line, dtype=np.float32)
            if len(arr) >= 6:
                raw_loops.append(arr[:, ::-1])  # normalize to (row, col)
    elif sk_find_contours is not None:
        for c in sk_find_contours(padded, level=0.5):
            if len(c) >= 6:
                raw_loops.append(np.asarray(c, dtype=np.float32))

    rings_with_len: list[tuple[int, list[list[float]]]] = []
    for contour in raw_loops:
        approx = _rdp_simplify(contour, tol=simplify_tol)
        if len(approx) < 4:
            continue

        coords: list[list[float]] = []
        for r_pad, c_pad in approx:
            row = float(np.clip(r_pad - 1.0, 0.0, height))
            col = float(np.clip(c_pad - 1.0, 0.0, width))
            lon = min_lon + (col / float(width)) * (max_lon - min_lon)
            lat = max_lat - (row / float(height)) * (max_lat - min_lat)
            coords.append([round(lon, 6), round(lat, 6)])

        if coords[0] != coords[-1]:
            coords.append(coords[0])
        if len(coords) >= 4:
            rings_with_len.append((len(contour), coords))

    rings_with_len.sort(key=lambda item: item[0], reverse=True)
    return [ring for _, ring in rings_with_len[:max_polygons]]


def build_prediction_geojson(
    flood_mask: np.ndarray,
    permanent_water_mask: np.ndarray,
    high_risk_mask: np.ndarray,
    moderate_risk_mask: np.ndarray,
    geo: GeoMetadata,
    analysis_props: dict[str, Any],
) -> dict[str, Any] | None:
    """Build an RFC 7946 GeoJSON FeatureCollection for a georeferenced analysis."""
    if not geo.georeferenced:
        return None

    features: list[dict[str, Any]] = []

    if geo.bbox is not None:
        min_lon, min_lat, max_lon, max_lat = geo.bbox
        footprint_ring = [
            [min_lon, min_lat],
            [max_lon, min_lat],
            [max_lon, max_lat],
            [min_lon, max_lat],
            [min_lon, min_lat],
        ]
        features.append(
            {
                "type": "Feature",
                "properties": {
                    **analysis_props,
                    "layer": "non_flooded" if not analysis_props.get("is_flooded") else "scene_footprint",
                    "feature_label": (
                        "Non-Flooded Analyzed Region"
                        if not analysis_props.get("is_flooded")
                        else "Analyzed Scene Extent"
                    ),
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [footprint_ring],
                },
            }
        )

        water_rings = _polygonize_binary_mask(permanent_water_mask, geo.bbox, min_pixels=32, simplify_tol=1.8)
        if water_rings:
            features.append(
                {
                    "type": "Feature",
                    "properties": {
                        **analysis_props,
                        "layer": "permanent_water",
                        "feature_label": "Permanent Water Body",
                    },
                    "geometry": {
                        "type": "MultiPolygon",
                        "coordinates": [[r] for r in water_rings],
                    },
                }
            )

        mod_rings = _polygonize_binary_mask(moderate_risk_mask, geo.bbox, min_pixels=36, simplify_tol=2.0, max_polygons=12)
        if mod_rings:
            features.append(
                {
                    "type": "Feature",
                    "properties": {
                        **analysis_props,
                        "layer": "moderate_risk",
                        "feature_label": "Moderate Flood-Risk Zone",
                    },
                    "geometry": {
                        "type": "MultiPolygon",
                        "coordinates": [[r] for r in mod_rings],
                    },
                }
            )

        high_rings = _polygonize_binary_mask(high_risk_mask, geo.bbox, min_pixels=32, simplify_tol=1.8, max_polygons=14)
        if high_rings:
            features.append(
                {
                    "type": "Feature",
                    "properties": {
                        **analysis_props,
                        "layer": "high_risk",
                        "feature_label": "High Flood-Risk Margin",
                    },
                    "geometry": {
                        "type": "MultiPolygon",
                        "coordinates": [[r] for r in high_rings],
                    },
                }
            )

        flood_rings = _polygonize_binary_mask(flood_mask, geo.bbox, min_pixels=28, simplify_tol=1.5, max_polygons=20)
        if flood_rings:
            features.append(
                {
                    "type": "Feature",
                    "properties": {
                        **analysis_props,
                        "layer": "flooded",
                        "feature_label": "Detected Flooded Area",
                    },
                    "geometry": {
                        "type": "MultiPolygon",
                        "coordinates": [[r] for r in flood_rings],
                    },
                }
            )

    elif geo.center_lat is not None and geo.center_lon is not None:
        features.append(
            {
                "type": "Feature",
                "properties": {
                    **analysis_props,
                    "layer": "flooded" if analysis_props.get("is_flooded") else "non_flooded",
                    "feature_label": analysis_props.get("prediction_label", "Analyzed Location"),
                },
                "geometry": {
                    "type": "Point",
                    "coordinates": [geo.center_lon, geo.center_lat],
                },
            }
        )

    return {
        "type": "FeatureCollection",
        "features": features,
    }
