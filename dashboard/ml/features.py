"""Shared optical & spectral feature extraction for FloodLens AI.

Used identically during model training and FastAPI inference to guarantee
zero train-serve feature skew across GeoTIFF, PNG, and JPEG inputs.
"""

from __future__ import annotations

import numpy as np
from scipy.ndimage import sobel, uniform_filter

FEATURE_NAMES = [
    "red_reflectance",
    "green_reflectance",
    "blue_reflectance",
    "ngrdi_green_red",
    "br_water_chromaticity",
    "smooth_water_index",
]

CLASS_NAMES = ["non_flooded", "permanent_water", "flooded"]
CLASS_LABELS = {
    0: "Non-Flooded Land",
    1: "Permanent Water Body",
    2: "Detected Flood Inundation",
}


def extract_spectral_features(rgb_float: np.ndarray) -> np.ndarray:
    """Convert an RGB float32 array in [0, 1] of shape (H, W, 3) into (6, H, W).

    Channels:
      0: R reflectance [0, 1]
      1: G reflectance [0, 1]
      2: B reflectance [0, 1]
      3: NGRDI = (G - R) / (G + R + eps) rescaled to [0, 1]
      4: Blue-Red chromaticity = (B - R) / (B + R + eps) rescaled to [0, 1]
      5: Smoothness-weighted low-texture luminance feature [0, 1]
    """
    if rgb_float.ndim != 3 or rgb_float.shape[2] < 3:
        raise ValueError(f"Expected (H, W, >=3) RGB array, got shape {rgb_float.shape}")

    rgb = np.clip(rgb_float[..., :3].astype(np.float32), 0.0, 1.0)
    r = rgb[..., 0]
    g = rgb[..., 1]
    b = rgb[..., 2]
    eps = 1e-5

    # Normalized Green-Red Difference Index (separates vegetation from bare soil/turbid water)
    ngrdi = (g - r) / (g + r + eps)
    ngrdi_norm = np.clip((ngrdi + 1.0) * 0.5, 0.0, 1.0)

    # Blue-Red Water Chromaticity (separates clear deep water from silt/floodwater & dry terrain)
    br_idx = (b - r) / (b + r + eps)
    br_norm = np.clip((br_idx + 1.0) * 0.5, 0.0, 1.0)

    # Local texture smoothness (water bodies and flood sheets have lower micro-gradient variance)
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    gx = sobel(lum, axis=1)
    gy = sobel(lum, axis=0)
    grad_mag = np.hypot(gx, gy)
    local_grad = uniform_filter(grad_mag, size=5)
    smoothness = np.exp(-4.5 * local_grad)

    # Chromatic saturation (max - min)
    c_max = np.maximum(np.maximum(r, g), b)
    c_min = np.minimum(np.minimum(r, g), b)
    sat = (c_max - c_min) / (c_max + eps)
    smooth_water = np.clip(0.65 * smoothness + 0.35 * (1.0 - sat), 0.0, 1.0)

    stacked = np.stack([r, g, b, ngrdi_norm, br_norm, smooth_water], axis=0).astype(
        np.float32
    )
    return stacked
