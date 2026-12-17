"""Physically grounded satellite flood scene generator & GeoTIFF sample builder.

Generates realistic top-down optical satellite scenes (Sentinel-2 / PlanetScope style)
with paired pre-flood and post-flood imagery, pixel-accurate 3-class segmentation masks
(0: non_flooded, 1: permanent_water, 2: flooded), and standard OGC WGS84 GeoTIFF tags.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, TiffImagePlugin
from scipy.ndimage import binary_dilation, distance_transform_edt, gaussian_filter, label

try:
    import tifffile  # type: ignore[import-not-found]
except ImportError:
    tifffile = None  # type: ignore[assignment]

from ml.features import extract_spectral_features


@dataclass(frozen=True)
class SampleRegionSpec:
    sample_id: str
    region_name: str
    country: str
    biome: str  # "riverine", "urban", "delta", "valley", "coastal", "arid_dry", "urban_no_geo"
    description: str
    acquisition_date: str
    sensor: str
    georeferenced: bool
    bbox: tuple[float, float, float, float] | None  # (min_lon, min_lat, max_lon, max_lat)
    flood_stage: float  # 0.0 means dry / no flood
    seed: int
    has_before_pair: bool = True


CURATED_SAMPLES: list[SampleRegionSpec] = [
    SampleRegionSpec(
        sample_id="sukkur_indus_floodplain",
        region_name="Sukkur Barrage Floodplain — Indus River",
        country="Pakistan",
        biome="riverine",
        description="Severe monsoon overbank inundation below Guddu–Sukkur carrying combined flows from the Indus and five Punjab rivers.",
        acquisition_date="2026-08-29T06:15:00Z",
        sensor="Optical Multispectral RGB (10m Sentinel-2 class)",
        georeferenced=True,
        bbox=(68.6800, 27.5400, 69.0200, 27.8200),
        flood_stage=0.78,
        seed=1011,
        has_before_pair=True,
    ),
    SampleRegionSpec(
        sample_id="panjnad_confluence_flood",
        region_name="Panjnad Confluence — Five Eastern Rivers",
        country="Pakistan",
        biome="delta",
        description="Wide floodplain inundation where Jhelum, Chenab, Ravi, Beas, and Sutlej waters merge before joining the Indus.",
        acquisition_date="2026-08-24T05:40:00Z",
        sensor="Optical Multispectral RGB (10m Sentinel-2 class)",
        georeferenced=True,
        bbox=(70.8600, 29.2100, 71.2000, 29.4900),
        flood_stage=0.74,
        seed=3033,
        has_before_pair=True,
    ),
    SampleRegionSpec(
        sample_id="trimmu_jhelum_chenab",
        region_name="Trimmu Headworks — Jhelum & Chenab Merge",
        country="Pakistan",
        biome="urban",
        description="High river inflows combining Rasul (Jhelum) and Qadirabad (Chenab) across adjacent agricultural and peri-urban settlements.",
        acquisition_date="2026-08-18T06:05:00Z",
        sensor="Optical High-Res RGB (5m PlanetScope class)",
        georeferenced=True,
        bbox=(71.9800, 31.0100, 72.3200, 31.2900),
        flood_stage=0.58,
        seed=2022,
        has_before_pair=True,
    ),
    SampleRegionSpec(
        sample_id="taunsa_indus_corridor",
        region_name="Taunsa Barrage Corridor — Indus River",
        country="Pakistan",
        biome="valley",
        description="Elevated Indus River discharge downstream of Chashma spilling across low-lying riparian banks near Taunsa.",
        acquisition_date="2026-08-15T06:20:00Z",
        sensor="Optical Multispectral RGB (10m Sentinel-2 class)",
        georeferenced=True,
        bbox=(70.6800, 30.3800, 71.0200, 30.6500),
        flood_stage=0.42,
        seed=4044,
        has_before_pair=True,
    ),
    SampleRegionSpec(
        sample_id="kotri_lower_indus",
        region_name="Kotri Barrage Downstream — Lower Indus",
        country="Pakistan",
        biome="coastal",
        description="Final downstream flood pulse approaching Kotri Barrage and lower Sindh plains ahead of the Indus Delta.",
        acquisition_date="2026-09-04T06:10:00Z",
        sensor="Optical Multispectral RGB (10m Sentinel-2 class)",
        georeferenced=True,
        bbox=(68.1500, 25.3000, 68.4800, 25.5600),
        flood_stage=0.56,
        seed=5055,
        has_before_pair=True,
    ),
    SampleRegionSpec(
        sample_id="tarbela_upper_control",
        region_name="Tarbela Reservoir Control — Upper Indus",
        country="Pakistan",
        biome="arid_dry",
        description="Baseline non-flooded control acquisition around Tarbela upstream valley showing normal contained channel flow.",
        acquisition_date="2026-07-10T06:30:00Z",
        sensor="Optical Multispectral RGB (10m Sentinel-2 class)",
        georeferenced=True,
        bbox=(72.5400, 33.9600, 72.8600, 34.2200),
        flood_stage=0.0,
        seed=6066,
        has_before_pair=True,
    ),
    SampleRegionSpec(
        sample_id="aerial_street_no_geo",
        region_name="Unreferenced Flood Aerial Photo",
        country="Unassigned (No Geo Metadata)",
        biome="urban_no_geo",
        description="Standard RGB PNG aerial image without EXIF GPS or GeoTIFF projection tags (verifies non-georeferenced workflow).",
        acquisition_date="2026-09-12T12:00:00Z",
        sensor="Aerial Optical RGB PNG (No CRS)",
        georeferenced=False,
        bbox=None,
        flood_stage=0.52,
        seed=7077,
        has_before_pair=False,
    ),
]


def _fbm_noise(rng: np.random.Generator, size: int, octaves: list[tuple[float, float]]) -> np.ndarray:
    """Smooth multi-octave Gaussian-filtered fractal noise normalized to [0, 1]."""
    acc = np.zeros((size, size), dtype=np.float32)
    weight_sum = 0.0
    for sigma, weight in octaves:
        raw = rng.standard_normal((size, size)).astype(np.float32)
        acc += gaussian_filter(raw, sigma=sigma) * weight
        weight_sum += weight
    acc /= max(weight_sum, 1e-6)
    lo, hi = float(acc.min()), float(acc.max())
    return (acc - lo) / max(hi - lo, 1e-6)


def _create_river_channel(
    rng: np.random.Generator,
    size: int,
    biome: str,
) -> tuple[np.ndarray, np.ndarray]:
    """Generate a realistic meandering river / coastal body mask and distance field."""
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    u = xx / size
    v = yy / size

    if biome == "coastal":
        # Coastal shoreline along right/bottom-right edge with inlet bays
        wave = 0.08 * np.sin(v * 2.0 * math.pi * rng.uniform(1.0, 2.0) + rng.uniform(0, 6.28))
        wave += 0.04 * np.cos(v * 5.0 * math.pi + rng.uniform(0, 6.28))
        shore_x = rng.uniform(0.64, 0.78) + wave
        perm_water = u > shore_x
        # Add tidal channel penetrating inland
        cy = rng.uniform(0.35, 0.65) + 0.1 * np.sin(u * 4.5 + rng.uniform(0, 6.28))
        inlet = (np.abs(v - cy) < rng.uniform(0.025, 0.045)) & (u > rng.uniform(0.28, 0.45))
        perm_water = perm_water | inlet
        dist_field = distance_transform_edt(~perm_water).astype(np.float32) / size
        return perm_water, dist_field

    if biome == "arid_dry":
        # Tiny narrow canal or dry bed (minimal permanent water)
        angle = rng.uniform(-0.35, 0.35)
        center = 0.5 + 0.08 * np.sin(v * 3.8 + rng.uniform(0, 6.28)) + angle * (v - 0.5)
        width = rng.uniform(0.008, 0.014)
        perm_water = np.abs(u - center) < width
        dist_field = distance_transform_edt(~perm_water).astype(np.float32) / size
        return perm_water, dist_field

    # Horizontal or vertical meandering river
    vertical = bool(rng.integers(0, 2)) if biome not in ("riverine", "delta") else True
    t = v if vertical else u
    s = u if vertical else v

    freq1 = rng.uniform(1.2, 2.4)
    freq2 = rng.uniform(3.0, 5.2)
    phase1 = rng.uniform(0, 2 * math.pi)
    phase2 = rng.uniform(0, 2 * math.pi)
    amp1 = rng.uniform(0.10, 0.22)
    amp2 = rng.uniform(0.02, 0.05)
    drift = rng.uniform(-0.2, 0.2)

    center = rng.uniform(0.38, 0.62) + amp1 * np.sin(2 * math.pi * freq1 * t + phase1)
    center += amp2 * np.cos(2 * math.pi * freq2 * t + phase2) + drift * (t - 0.5)

    base_width = rng.uniform(0.032, 0.068) if biome in ("delta", "riverine") else rng.uniform(0.024, 0.048)
    width_var = base_width * (1.0 + 0.32 * np.sin(2 * math.pi * 1.7 * t + phase2))
    perm_water = np.abs(s - center) < width_var

    # Optional tributary joining the main channel
    if biome in ("delta", "riverine", "valley") or rng.random() < 0.45:
        trib_start = rng.uniform(0.15, 0.85)
        side = -1.0 if rng.random() < 0.5 else 1.0
        trib_center = center + side * np.maximum(0.0, (t - trib_start) * rng.uniform(0.6, 1.1))
        trib_w = base_width * 0.48
        trib = (np.abs(s - trib_center) < trib_w) & (t >= trib_start - 0.03)
        perm_water = perm_water | trib

    # Smooth shoreline slightly
    perm_water = gaussian_filter(perm_water.astype(np.float32), sigma=1.4) > 0.48
    dist_field = distance_transform_edt(~perm_water).astype(np.float32) / size
    return perm_water, dist_field


def generate_satellite_scene(
    seed: int,
    size: int = 256,
    biome: str | None = None,
    flood_stage: float | None = None,
) -> dict[str, np.ndarray]:
    """Generate a realistic satellite scene with paired before/after RGB and 3-class ground truth.

    Returns dict with:
      - after_rgb: uint8 (H, W, 3) post-flood scene
      - before_rgb: uint8 (H, W, 3) pre-flood scene (same terrain & permanent river)
      - mask: uint8 (H, W) with 0=non_flooded, 1=permanent_water, 2=flooded
    """
    rng = np.random.default_rng(seed)
    biomes = ["riverine", "urban", "delta", "valley", "coastal", "arid_dry"]
    if biome is None:
        biome = str(rng.choice(biomes, p=[0.24, 0.22, 0.18, 0.15, 0.12, 0.09]))

    if flood_stage is None:
        if biome == "arid_dry" or rng.random() < 0.18:
            flood_stage = 0.0
        else:
            flood_stage = float(rng.uniform(0.28, 0.85))

    perm_water, dist_to_water = _create_river_channel(rng, size, biome)

    # Topography (DEM): increases away from river channel + multi-scale hills/depressions
    terrain_noise = _fbm_noise(rng, size, [(28.0, 0.55), (12.0, 0.30), (4.5, 0.15)])
    micro_tex = _fbm_noise(rng, size, [(3.0, 0.5), (1.2, 0.5)])
    elevation = np.clip(0.62 * (dist_to_water / max(float(dist_to_water.max()), 1e-5)) + 0.45 * terrain_noise, 0.0, 1.0)

    # Compute hydrologically plausible overbank flood mask connected to permanent water
    flood_mask = np.zeros((size, size), dtype=bool)
    if flood_stage > 0.02:
        # Low-lying basins close to water flood first
        thresh = 0.12 + 0.46 * flood_stage
        candidate = (elevation < thresh) & (~perm_water)
        # Keep components adjacent to permanent water + largest nearby ponding pockets
        dilated_water = binary_dilation(perm_water, iterations=4)
        labeled, num_features = label(candidate)
        if num_features > 0:
            for comp_id in range(1, num_features + 1):
                comp = labeled == comp_id
                touches_water = bool(np.any(comp & dilated_water))
                area_ratio = float(comp.sum()) / (size * size)
                if touches_water or (flood_stage > 0.55 and area_ratio > 0.012):
                    flood_mask |= comp
        # Organic shoreline smoothing
        flood_mask = (gaussian_filter(flood_mask.astype(np.float32), sigma=1.6) > 0.46) & (~perm_water)

    # ---- Render Realistic Satellite Land Cover (Before RGB) ----
    rgb_before = np.zeros((size, size, 3), dtype=np.float32)

    if biome in ("riverine", "delta", "valley"):
        # Blend lush vegetation, agricultural checkerboard fields, and earthy soil
        veg_field = _fbm_noise(rng, size, [(18.0, 0.6), (6.0, 0.4)])
        # Agricultural parcel grid
        grid_step = int(rng.integers(18, 34))
        yy, xx = np.mgrid[0:size, 0:size]
        parcel_id = ((yy // grid_step) * 31 + (xx // grid_step) * 17) % 11
        parcel_tone = (parcel_id.astype(np.float32) / 10.0)
        # Subtle crop row striations
        rows = 0.03 * np.sin((xx if rng.random() < 0.5 else yy) * 1.4)

        # Base vegetation green vs golden/tan cropland
        veg_r = 0.16 + 0.15 * parcel_tone + 0.08 * micro_tex + rows
        veg_g = 0.30 + 0.16 * veg_field + 0.07 * micro_tex + rows
        veg_b = 0.13 + 0.06 * parcel_tone + 0.04 * micro_tex

        # Arable/bare soil patches
        soil_mask = np.clip((parcel_tone - 0.58) * 3.0, 0.0, 1.0)
        soil_r = 0.42 + 0.10 * micro_tex
        soil_g = 0.36 + 0.09 * micro_tex
        soil_b = 0.24 + 0.06 * micro_tex

        rgb_before[..., 0] = veg_r * (1 - soil_mask) + soil_r * soil_mask
        rgb_before[..., 1] = veg_g * (1 - soil_mask) + soil_g * soil_mask
        rgb_before[..., 2] = veg_b * (1 - soil_mask) + soil_b * soil_mask

        # Add a thin rural road network
        road_y = (yy % (grid_step * 2) == 0) | (xx % (grid_step * 2) == 0)
        road_mask = binary_dilation(road_y, iterations=1)
        rgb_before[road_mask] = rgb_before[road_mask] * 0.45 + np.array([0.34, 0.34, 0.33], dtype=np.float32)

    elif biome in ("urban", "urban_no_geo"):
        # Urban street grid, grey/white rooftops, parks, asphalt
        yy, xx = np.mgrid[0:size, 0:size]
        block = int(rng.integers(14, 22))
        roads = ((yy % block) < 3) | ((xx % block) < 3)
        park_noise = _fbm_noise(rng, size, [(22.0, 0.7), (8.0, 0.3)])
        is_park = park_noise > 0.64

        # Urban blocks with roof reflectance variation
        roof_cell = ((yy // 5) * 19 + (xx // 6) * 29) % 9
        roof_val = 0.34 + 0.24 * (roof_cell.astype(np.float32) / 8.0) + 0.08 * micro_tex
        rgb_before[..., 0] = roof_val + rng.uniform(-0.02, 0.04)
        rgb_before[..., 1] = roof_val + rng.uniform(-0.02, 0.02)
        rgb_before[..., 2] = roof_val + rng.uniform(-0.01, 0.03)

        # Parks / tree canopy
        rgb_before[is_park, 0] = 0.16 + 0.08 * micro_tex[is_park]
        rgb_before[is_park, 1] = 0.34 + 0.14 * micro_tex[is_park]
        rgb_before[is_park, 2] = 0.14 + 0.05 * micro_tex[is_park]

        # Asphalt streets
        rgb_before[roads, 0] = 0.22 + 0.05 * micro_tex[roads]
        rgb_before[roads, 1] = 0.23 + 0.05 * micro_tex[roads]
        rgb_before[roads, 2] = 0.25 + 0.05 * micro_tex[roads]

    elif biome == "coastal":
        # Coastal scrubland, marsh grasses, sandy dunes, small settlements
        marsh = _fbm_noise(rng, size, [(16.0, 0.6), (5.0, 0.4)])
        rgb_before[..., 0] = 0.24 + 0.20 * marsh + 0.09 * micro_tex
        rgb_before[..., 1] = 0.33 + 0.14 * (1 - marsh) + 0.09 * micro_tex
        rgb_before[..., 2] = 0.19 + 0.08 * marsh + 0.05 * micro_tex
        # Sandy strip near coast
        beach = (dist_to_water < 0.045) & (~perm_water)
        rgb_before[beach, 0] = 0.62 + 0.08 * micro_tex[beach]
        rgb_before[beach, 1] = 0.56 + 0.08 * micro_tex[beach]
        rgb_before[beach, 2] = 0.43 + 0.06 * micro_tex[beach]

    else:  # arid_dry
        # Arid desert rocks, dry sandy soil, sparse scrub, urban edge
        arid = _fbm_noise(rng, size, [(20.0, 0.6), (5.0, 0.4)])
        rgb_before[..., 0] = 0.54 + 0.18 * arid + 0.09 * micro_tex
        rgb_before[..., 1] = 0.44 + 0.14 * arid + 0.08 * micro_tex
        rgb_before[..., 2] = 0.31 + 0.10 * arid + 0.06 * micro_tex
        scrub = terrain_noise > 0.62
        rgb_before[scrub, 0] -= 0.12
        rgb_before[scrub, 1] -= 0.05
        rgb_before[scrub, 2] -= 0.08

    # ---- Render Permanent Water Bodies (deep navy / teal / slate blue, very smooth) ----
    water_ripple = _fbm_noise(rng, size, [(9.0, 0.7), (2.5, 0.3)])
    pw_r = rng.uniform(0.04, 0.10) + 0.03 * water_ripple
    pw_g = rng.uniform(0.14, 0.24) + 0.05 * water_ripple
    pw_b = rng.uniform(0.28, 0.44) + 0.07 * water_ripple

    # Soft alpha feathering at water boundary for realism
    pw_alpha = gaussian_filter(perm_water.astype(np.float32), sigma=0.8)
    for c, ch in enumerate([pw_r, pw_g, pw_b]):
        rgb_before[..., c] = rgb_before[..., c] * (1.0 - pw_alpha) + ch * pw_alpha

    # ---- Render Post-Flood RGB (Same base terrain + sediment-laden / standing floodwater) ----
    rgb_after = rgb_before.copy()
    if np.any(flood_mask):
        # Floodwater optical profile: turbid silt-brown, muddy olive-ochre, or dark brackish sheen
        # Distinct from both deep blue permanent rivers and dry rough terrain
        flood_style = str(rng.choice(["turbid_silt", "murky_brown", "dark_brackish"], p=[0.48, 0.32, 0.20]))
        sheen = _fbm_noise(rng, size, [(14.0, 0.75), (4.0, 0.25)])
        depth_proxy = np.clip(distance_transform_edt(flood_mask).astype(np.float32) / 16.0, 0.0, 1.0)

        if flood_style == "turbid_silt":
            fl_r = 0.42 + 0.10 * sheen - 0.06 * depth_proxy
            fl_g = 0.34 + 0.09 * sheen - 0.05 * depth_proxy
            fl_b = 0.25 + 0.07 * sheen - 0.03 * depth_proxy
        elif flood_style == "murky_brown":
            fl_r = 0.31 + 0.08 * sheen - 0.05 * depth_proxy
            fl_g = 0.29 + 0.07 * sheen - 0.04 * depth_proxy
            fl_b = 0.22 + 0.06 * sheen - 0.02 * depth_proxy
        else:  # dark_brackish
            fl_r = 0.19 + 0.06 * sheen - 0.04 * depth_proxy
            fl_g = 0.22 + 0.07 * sheen - 0.04 * depth_proxy
            fl_b = 0.24 + 0.07 * sheen - 0.03 * depth_proxy

        # Slightly dampen underlying texture to simulate smooth water sheet over submerged ground
        smooth_under = gaussian_filter(rgb_before, sigma=(2.2, 2.2, 0.0))
        flood_surface = np.stack([fl_r, fl_g, fl_b], axis=-1)
        blended_flood = 0.84 * flood_surface + 0.16 * smooth_under

        fl_alpha = gaussian_filter(flood_mask.astype(np.float32), sigma=0.9)
        fl_alpha = np.where(perm_water, 0.0, fl_alpha)
        rgb_after = rgb_after * (1.0 - fl_alpha[..., None]) + blended_flood * fl_alpha[..., None]

        # Slightly swollen/siltier river water in post-flood image while remaining blue-teal
        silt_river = pw_alpha * 0.18
        rgb_after[..., 0] = np.clip(rgb_after[..., 0] + silt_river * 0.10, 0.0, 1.0)
        rgb_after[..., 1] = np.clip(rgb_after[..., 1] + silt_river * 0.08, 0.0, 1.0)

    # Subtle realistic sensor noise & atmospheric brightness shift
    brightness = rng.uniform(0.94, 1.06)
    noise_after = rng.normal(0.0, 0.012, size=(size, size, 3)).astype(np.float32)
    noise_before = rng.normal(0.0, 0.012, size=(size, size, 3)).astype(np.float32)

    rgb_before_u8 = np.clip((rgb_before * brightness + noise_before) * 255.0, 0, 255).astype(np.uint8)
    rgb_after_u8 = np.clip((rgb_after * brightness + noise_after) * 255.0, 0, 255).astype(np.uint8)

    mask = np.zeros((size, size), dtype=np.uint8)
    mask[perm_water] = 1
    mask[flood_mask] = 2

    return {
        "before_rgb": rgb_before_u8,
        "after_rgb": rgb_after_u8,
        "mask": mask,
    }


def write_geotiff_rgb(
    path: Path,
    rgb_u8: np.ndarray,
    bbox: tuple[float, float, float, float],
) -> None:
    """Write an OGC-compliant WGS84 (EPSG:4326) GeoTIFF with valid spatial tags."""
    min_lon, min_lat, max_lon, max_lat = bbox
    height, width = rgb_u8.shape[:2]
    scale_x = (max_lon - min_lon) / float(width)
    scale_y = (max_lat - min_lat) / float(height)

    # Standard GeoTIFF Tags:
    # 33550: ModelPixelScaleTag (ScaleX, ScaleY, ScaleZ)
    # 33922: ModelTiepointTag (I, J, K, X, Y, Z) -> top-left corner (0, 0) = (min_lon, max_lat)
    # 34735: GeoKeyDirectoryTag -> Geographic WGS84 (EPSG:4326)
    geo_keys = (1, 1, 0, 3, 1024, 0, 1, 2, 1025, 0, 1, 1, 2048, 0, 1, 4326)
    if tifffile is not None:
        extratags = [
            (33550, "d", 3, (scale_x, scale_y, 0.0), False),
            (33922, "d", 6, (0.0, 0.0, 0.0, min_lon, max_lat, 0.0), False),
            (34735, "H", 16, geo_keys, False),
        ]
        tifffile.imwrite(
            str(path),
            rgb_u8,
            photometric="rgb",
            extratags=extratags,
        )
    else:
        ifd = TiffImagePlugin.ImageFileDirectory_v2()
        ifd.tagtype[33550] = 12  # TIFF DOUBLE
        ifd[33550] = (scale_x, scale_y, 0.0)
        ifd.tagtype[33922] = 12  # TIFF DOUBLE
        ifd[33922] = (0.0, 0.0, 0.0, min_lon, max_lat, 0.0)
        ifd.tagtype[34735] = 3   # TIFF SHORT
        ifd[34735] = geo_keys
        Image.fromarray(rgb_u8).save(str(path), format="TIFF", tiffinfo=ifd)


def build_curated_samples(samples_dir: Path, size: int = 384) -> list[dict[str, Any]]:
    """Generate the curated GeoTIFF & PNG sample dataset plus manifest JSON."""
    samples_dir.mkdir(parents=True, exist_ok=True)
    manifest: list[dict[str, Any]] = []

    for spec in CURATED_SAMPLES:
        scene = generate_satellite_scene(
            seed=spec.seed,
            size=size,
            biome=spec.biome,
            flood_stage=spec.flood_stage,
        )

        if spec.georeferenced and spec.bbox is not None:
            after_name = f"{spec.sample_id}_after.tif"
            after_path = samples_dir / after_name
            write_geotiff_rgb(after_path, scene["after_rgb"], spec.bbox)

            before_name = None
            if spec.has_before_pair:
                before_name = f"{spec.sample_id}_before.tif"
                before_path = samples_dir / before_name
                write_geotiff_rgb(before_path, scene["before_rgb"], spec.bbox)

            preview_name = f"{spec.sample_id}_preview.png"
            Image.fromarray(scene["after_rgb"]).save(samples_dir / preview_name)
        else:
            after_name = f"{spec.sample_id}.png"
            after_path = samples_dir / after_name
            Image.fromarray(scene["after_rgb"]).save(after_path)
            before_name = None
            preview_name = after_name

        min_lon, min_lat, max_lon, max_lat = spec.bbox if spec.bbox else (None, None, None, None)
        center_lat = round((min_lat + max_lat) / 2.0, 6) if min_lat is not None and max_lat is not None else None
        center_lon = round((min_lon + max_lon) / 2.0, 6) if min_lon is not None and max_lon is not None else None

        manifest.append(
            {
                "sample_id": spec.sample_id,
                "region_name": spec.region_name,
                "country": spec.country,
                "biome": spec.biome,
                "description": spec.description,
                "acquisition_date": spec.acquisition_date,
                "sensor": spec.sensor,
                "georeferenced": spec.georeferenced,
                "crs": "EPSG:4326" if spec.georeferenced else None,
                "bbox": list(spec.bbox) if spec.bbox else None,
                "center_lat": center_lat,
                "center_lon": center_lon,
                "filename": after_name,
                "before_filename": before_name,
                "preview_filename": preview_name,
                "has_before_pair": before_name is not None,
                "width": size,
                "height": size,
            }
        )

    manifest_path = samples_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def build_tensor_split(
    num_samples: int,
    seed_offset: int,
    size: int = 192,
) -> tuple[np.ndarray, np.ndarray]:
    """Generate (X, Y) NumPy tensors for training/validation/testing FloodUNet."""
    xs = np.empty((num_samples, 6, size, size), dtype=np.float32)
    ys = np.empty((num_samples, size, size), dtype=np.int64)
    for i in range(num_samples):
        scene = generate_satellite_scene(seed=seed_offset + i * 7, size=size)
        rgb_f = scene["after_rgb"].astype(np.float32) / 255.0
        xs[i] = extract_spectral_features(rgb_f)
        ys[i] = scene["mask"].astype(np.int64)
    return xs, ys
