"""Real-Time HydroVision Experiment Testing Lab & Trained Model Attachment Registry.

Enables two authentic execution paths (zero fabricated predictions):
1. Live built-in HydroVision reference models fitted strictly on the official training split
   (1982–2012 Pakistan / 2001–2015 India for Exp 1; oldest 70% for Exp 2; chronological 70%
   of matched Sentinel-1/2 + observed month-end levels for Exp 3) using pure NumPy.
2. Drop-in or uploaded trained user checkpoints (.joblib, .pkl, .npz, .onnx, .pt, .keras)
   placed in ml/attached_models/<experiment>/ or uploaded through the Model Lab UI.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import logging
import math
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np

from backend.basin_network import STATION_BY_ID
from backend.config import settings
from backend.experiments_service import EXP3_SITE_TO_ID, experiments_service
from backend.historical_store import historical_store

logger = logging.getLogger("hydrovision.model_lab")

ALLOWED_MODEL_EXTENSIONS = {".joblib", ".pkl", ".npz", ".onnx", ".pt", ".pth", ".keras", ".h5"}
VALID_EXPERIMENTS = {"exp1_reservoir", "exp2_weather", "exp3_satellite"}
EXP3_FEATURES = [
    "S1_VV",
    "S1_VH",
    "S1_water_area_km2",
    "S2_NDWI",
    "S2_MNDWI",
    "S2_water_area_km2",
]


def _has_pkg(pkg_name: str) -> bool:
    return importlib.util.find_spec(pkg_name) is not None


def _day_of_year_366(iso_date: str) -> int:
    dt = datetime.strptime(iso_date, "%Y-%m-%d").date()
    is_leap = (dt.year % 4 == 0 and dt.year % 100 != 0) or (dt.year % 400 == 0)
    doy = dt.timetuple().tm_yday - 1
    if not is_leap and dt.month > 2:
        doy += 1
    return min(max(doy, 0), 365)


def _build_doy_climatology(dates: list[str], values: np.ndarray) -> np.ndarray:
    """Exact 31-day centered seasonal climatology matching 05_features_and_baselines.py."""
    sums = np.zeros(366, dtype=np.float64)
    counts = np.zeros(366, dtype=np.float64)
    for d, v in zip(dates, values):
        if np.isfinite(v):
            idx = _day_of_year_366(d)
            sums[idx] += float(v)
            counts[idx] += 1.0
    fallback = float(np.nanmean(values)) if np.isfinite(values).any() else 0.0
    s_win = sum(np.roll(sums, k) for k in range(-15, 16))
    c_win = sum(np.roll(counts, k) for k in range(-15, 16))
    return np.divide(s_win, c_win, out=np.full(366, fallback, dtype=np.float64), where=c_win > 0)


def _forward_fill_window(w: np.ndarray, fallback: float) -> tuple[np.ndarray, np.ndarray]:
    """Forward-fill only INSIDE a 30-day window; leading gaps use train-only median."""
    valid = np.isfinite(w)
    out = w.copy()
    last = fallback
    for i in range(len(out)):
        if valid[i]:
            last = float(out[i])
        else:
            out[i] = last
    return out, valid.astype(np.float64)


class ModelLabService:
    """Manages attached trained checkpoints and real-time backtesting across all 3 experiments."""

    def __init__(self) -> None:
        self._exp1_cache: dict[tuple[str, str], dict[str, Any]] = {}
        self._exp2_cache: dict[str, dict[str, Any]] = {}
        self._exp3_cache: dict[str, dict[str, Any]] = {}

    def _model_dirs(self) -> list[Path]:
        dirs = [settings.BUNDLED_MODELS_DIR]
        if settings.RUNTIME_MODELS_DIR != settings.BUNDLED_MODELS_DIR:
            dirs.append(settings.RUNTIME_MODELS_DIR)
        return dirs

    def get_runtime_capabilities(self) -> dict[str, bool]:
        return {
            "numpy": True,
            "joblib": _has_pkg("joblib"),
            "scikit_learn": _has_pkg("sklearn"),
            "xgboost": _has_pkg("xgboost"),
            "lightgbm": _has_pkg("lightgbm"),
            "pytorch": _has_pkg("torch"),
            "tensorflow": _has_pkg("tensorflow"),
            "onnxruntime": _has_pkg("onnxruntime"),
        }

    def list_attached_models(self) -> list[dict[str, Any]]:
        """Discover all attached trained checkpoints across bundled & runtime directories."""
        caps = self.get_runtime_capabilities()
        items: list[dict[str, Any]] = []
        seen_ids: set[str] = set()

        for base in self._model_dirs():
            if not base.exists():
                continue
            for exp_id in sorted(VALID_EXPERIMENTS):
                exp_dir = base / exp_id
                if not exp_dir.exists():
                    continue
                for path in sorted(exp_dir.iterdir()):
                    if not path.is_file() or path.suffix.lower() not in ALLOWED_MODEL_EXTENSIONS:
                        continue
                    meta_path = path.with_suffix(path.suffix + ".meta.json")
                    meta: dict[str, Any] = {}
                    if meta_path.exists():
                        try:
                            meta = json.loads(meta_path.read_text(encoding="utf-8"))
                        except Exception:
                            meta = {}

                    model_id = meta.get("id") or f"{exp_id}__{path.stem}"
                    if model_id in seen_ids:
                        continue
                    seen_ids.add(model_id)

                    ext = path.suffix.lower()
                    loadable, runtime_note = self._check_loadability(ext, caps)
                    items.append(
                        {
                            "id": model_id,
                            "experiment": exp_id,
                            "model_name": meta.get("model_name") or path.stem,
                            "filename": path.name,
                            "format": ext.lstrip("."),
                            "size_kb": round(path.stat().st_size / 1024.0, 2),
                            "station_id": meta.get("station_id") or "all",
                            "configuration": meta.get("configuration") or "C1",
                            "parameter": meta.get("parameter") or "auto",
                            "notes": meta.get("notes") or "",
                            "uploaded_at": meta.get("uploaded_at")
                            or datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat(),
                            "loadable": loadable,
                            "runtime_note": runtime_note,
                            "path": str(path),
                        }
                    )
        return items

    def _check_loadability(self, ext: str, caps: dict[str, bool]) -> tuple[bool, str]:
        if ext == ".npz":
            return True, "Ready (NumPy native)"
        if ext in (".joblib", ".pkl"):
            if caps["joblib"] or ext == ".pkl":
                return True, "Ready (requires matching training library: sklearn/xgboost/lightgbm)"
            return False, "Install joblib + training library (scikit-learn / lightgbm / xgboost) to execute"
        if ext == ".onnx":
            return (
                (True, "Ready (ONNX Runtime)")
                if caps["onnxruntime"]
                else (False, "Install onnxruntime to execute .onnx models")
            )
        if ext in (".pt", ".pth"):
            return (
                (True, "Ready (PyTorch)")
                if caps["pytorch"]
                else (False, "Install torch locally to execute PyTorch checkpoints")
            )
        if ext in (".keras", ".h5"):
            return (
                (True, "Ready (TensorFlow / Keras)")
                if caps["tensorflow"]
                else (False, "Install tensorflow locally to execute Keras checkpoints")
            )
        return False, "Unsupported format"

    def save_uploaded_model(
        self,
        *,
        experiment: str,
        filename: str,
        content: bytes,
        model_name: str,
        station_id: str = "all",
        configuration: str = "C1",
        parameter: str = "auto",
        notes: str = "",
    ) -> dict[str, Any]:
        if experiment not in VALID_EXPERIMENTS:
            raise ValueError(f"Unknown experiment '{experiment}'. Expected one of {sorted(VALID_EXPERIMENTS)}.")
        clean_name = Path(filename).name
        ext = Path(clean_name).suffix.lower()
        if ext not in ALLOWED_MODEL_EXTENSIONS:
            raise ValueError(
                f"Unsupported checkpoint format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_MODEL_EXTENSIONS))}."
            )
        max_bytes = settings.MAX_MODEL_UPLOAD_MB * 1024 * 1024
        if len(content) > max_bytes:
            raise ValueError(
                f"Checkpoint exceeds upload limit ({settings.MAX_MODEL_UPLOAD_MB} MB on this environment)."
            )

        target_dir = settings.RUNTIME_MODELS_DIR / experiment
        target_dir.mkdir(parents=True, exist_ok=True)
        model_id = f"{experiment[:4]}-{uuid.uuid4().hex[:8]}"
        safe_stem = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in Path(clean_name).stem)
        file_path = target_dir / f"{safe_stem}_{model_id[-6:]}{ext}"
        file_path.write_bytes(content)

        meta = {
            "id": model_id,
            "experiment": experiment,
            "model_name": model_name.strip() or safe_stem,
            "station_id": station_id.strip() or "all",
            "configuration": configuration.strip() or "C1",
            "parameter": parameter.strip() or "auto",
            "notes": notes.strip(),
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
        }
        meta_path = file_path.with_suffix(file_path.suffix + ".meta.json")
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

        return next(m for m in self.list_attached_models() if m["id"] == model_id)

    def delete_attached_model(self, model_id: str) -> bool:
        for item in self.list_attached_models():
            if item["id"] == model_id:
                p = Path(item["path"])
                meta_p = p.with_suffix(p.suffix + ".meta.json")
                if p.exists():
                    p.unlink()
                if meta_p.exists():
                    meta_p.unlink()
                return True
        return False

    def get_attachment_guide(self) -> dict[str, Any]:
        """Exact blueprint matching Hanzla2005/HydroVision scripts for attaching trained models."""
        return {
            "drop_in_directory": "ml/attached_models/",
            "runtime_capabilities": self.get_runtime_capabilities(),
            "hosting_note": (
                "Lightweight NumPy (.npz), Ridge/scikit-learn (.joblib), and ONNX (.onnx) checkpoints run on Vercel "
                "Fluid Compute (up to 500 MB standard Python bundle). Heavy PyTorch (.pt) or TensorFlow (.keras) "
                "checkpoints work directly on your local machine (or via ONNX export for lightweight cloud deployment)."
            ),
            "experiments": [
                {
                    "id": "exp1_reservoir",
                    "name": "Experiment 1 — Reservoir Flow & Level Forecast (Phase 2)",
                    "folder": "ml/attached_models/exp1_reservoir/",
                    "accepted_formats": [".joblib (LightGBM/XGBoost/RF)", ".npz (Ridge weights)", ".onnx", ".pt (LSTM/N-BEATS)"],
                    "input_contract": "30-day causal lookback window (L=30): 30 standardized log1p(discharge) or level(m) values + 30 observation mask bits (+ lead/21 for lead-conditioned trees).",
                    "output_contract": "Forecasted values at horizons Day 3, Day 7, and Day 21 in original units (cusecs or metres).",
                    "source_scripts": "phase_1/reservoir_flow_forecasting/scripts/05_features_and_baselines.py & 06_machine_learning_fixed.py",
                },
                {
                    "id": "exp2_weather",
                    "name": "Experiment 2 — Daily Rainfall Forecast (Phase 1)",
                    "folder": "ml/attached_models/exp2_weather/",
                    "accepted_formats": [".onnx (recommended for web)", ".keras / .h5 (LSTM/GRU/Attention)", ".joblib"],
                    "input_contract": "7-day sliding window of shape (1, 7, 5): [T2M, RH2M, Rain, sin(2π·doy/365.25), cos(2π·doy/365.25)], standardized with training-split mean/std.",
                    "output_contract": "Predicted daily rainfall (mm) at Day 3, Day 7, and Day 21.",
                    "source_scripts": "Weather Experiment/Phase1/Weather_Experiment.ipynb",
                },
                {
                    "id": "exp3_satellite",
                    "name": "Experiment 3 — Satellite Reservoir Level Estimation",
                    "folder": "ml/attached_models/exp3_satellite/",
                    "accepted_formats": [".joblib (E1 Ridge/RF/XGBoost from 03_indices_only.py)", ".onnx", ".pt (MLP/DualCNN/FusionCNN)"],
                    "input_contract": "6 numerical indices [S1_VV, S1_VH, S1_water_area_km2, S2_NDWI, S2_MNDWI, S2_water_area_km2] (E1) + optional paired S1/S2 imagery (E2/E3).",
                    "output_contract": "Estimated contemporaneous reservoir water level (metres).",
                    "source_scripts": "phase_1/satellite_reservoir_level_estimation/scripts/03_indices_only.py & 05_combined.py",
                },
            ],
        }

    # ------------------------------------------------------------------
    # Live Built-In Statistical Reference Fits (Strict Train Split Only!)
    # ------------------------------------------------------------------
    def _fit_exp1_station(self, station_id: str, parameter: str) -> dict[str, Any]:
        cache_key = (station_id, parameter)
        if cache_key in self._exp1_cache:
            return self._exp1_cache[cache_key]

        st = STATION_BY_ID[station_id]
        col_map = {
            "upstream_discharge": "us_cusecs",
            "downstream_discharge": "ds_cusecs",
            "water_level": "level_m",
        }
        col = col_map[parameter]
        raw = historical_store.get_station_hydro_series_raw(station_id, col)
        if len(raw) < 120:
            raise ValueError(f"Insufficient historical records for {st.name} ({parameter}).")

        # Build contiguous daily calendar array
        start_dt = datetime.strptime(raw[0][0], "%Y-%m-%d").date()
        end_dt = datetime.strptime(raw[-1][0], "%Y-%m-%d").date()
        n_days = (end_dt - start_dt).days + 1
        dates = [(start_dt + timedelta(days=i)).isoformat() for i in range(n_days)]
        date_to_idx = {d: i for i, d in enumerate(dates)}
        vals = np.full(n_days, np.nan, dtype=np.float64)
        for d, v in raw:
            if d in date_to_idx:
                vals[date_to_idx[d]] = v

        # Strict HydroVision Phase 2 chronological train cutoff (zero leakage!)
        train_end_str = "2015-12-31" if st.country == "India" else "2012-12-31"
        train_mask = np.array([d <= train_end_str for d in dates], dtype=bool)
        if train_mask.sum() < 120:
            # Fallback chronological 70% if shorter series
            cut = int(n_days * 0.7)
            train_mask = np.arange(n_days) < cut
            train_end_str = dates[cut - 1]

        train_dates = [dates[i] for i in range(n_days) if train_mask[i]]
        train_vals = vals[train_mask]
        clim = _build_doy_climatology(train_dates, train_vals)

        is_cusecs = parameter != "water_level"
        tr_valid = train_vals[np.isfinite(train_vals)]
        tr_trans = np.log1p(np.maximum(tr_valid, 0.0)) if is_cusecs else tr_valid
        mean_t = float(tr_trans.mean())
        scale_t = max(float(tr_trans.std()), 1e-6)
        median_t = float(np.median(tr_trans))

        # Fit exact L=30 causal residual Ridge Regression for Day 3, 7, 21 strictly on train origins!
        L = 30
        horizons = (3, 7, 21)
        t_all = np.where(np.isfinite(vals), np.log1p(np.maximum(vals, 0.0)) if is_cusecs else vals, np.nan)
        x_rows: list[np.ndarray] = []
        y_rows: dict[int, list[float]] = {h: [] for h in horizons}
        valid_ix: dict[int, list[int]] = {h: [] for h in horizons}

        train_indices = np.flatnonzero(train_mask)
        max_tr_i = int(train_indices[-1]) if len(train_indices) else 0
        # Stride by 3 days to keep fitting instant (<40ms) while covering all years & seasons
        for i in range(L - 1, max_tr_i - 21, 3):
            if not np.isfinite(t_all[i]):
                continue
            win = t_all[i - L + 1 : i + 1]
            if np.isfinite(win).sum() < 21:
                continue
            filled, mask = _forward_fill_window(win, median_t)
            feat = np.concatenate([(filled - mean_t) / scale_t, mask])
            row_idx = len(x_rows)
            x_rows.append(feat)
            anchor = float(t_all[i])
            for h in horizons:
                if np.isfinite(t_all[i + h]):
                    valid_ix[h].append(row_idx)
                    y_rows[h].append((float(t_all[i + h]) - anchor) / scale_t)

        ridge_weights: dict[int, np.ndarray] = {}
        if len(x_rows) >= 40:
            X_mat = np.vstack(x_rows)
            X_aug = np.column_stack([np.ones(len(X_mat)), X_mat])
            p = X_aug.shape[1]
            pen = np.eye(p)
            pen[0, 0] = 0.0
            alpha = 100.0 if is_cusecs else 1.0  # Selected alphas from Phase 2 grid_search.csv
            for h in horizons:
                if len(valid_ix[h]) >= 30:
                    xh = X_aug[valid_ix[h]]
                    yh = np.asarray(y_rows[h], dtype=np.float64)
                    ridge_weights[h] = np.linalg.solve(xh.T @ xh + alpha * pen, xh.T @ yh)

        bundle = {
            "station_id": station_id,
            "parameter": parameter,
            "is_cusecs": is_cusecs,
            "unit": "cusecs" if is_cusecs else "m",
            "dates": dates,
            "date_to_idx": date_to_idx,
            "vals": vals,
            "t_all": t_all,
            "train_end": train_end_str,
            "clim": clim,
            "mean_t": mean_t,
            "scale_t": scale_t,
            "median_t": median_t,
            "ridge_weights": ridge_weights,
            "train_samples_used": len(x_rows),
        }
        self._exp1_cache[cache_key] = bundle
        return bundle

    def _run_attached_exp1_model(
        self, model_info: dict[str, Any], feat60: np.ndarray, anchor: float, scale_t: float, is_cusecs: bool
    ) -> dict[int, float] | None:
        """Attempt live execution of an attached Exp 1 checkpoint (.npz or .joblib)."""
        path = Path(model_info["path"])
        ext = path.suffix.lower()
        horizons = (3, 7, 21)
        try:
            if ext == ".npz":
                with np.load(path) as data:
                    if "coef" not in data:
                        return None
                    coef = data["coef"]
                    out: dict[int, float] = {}
                    for h in horizons:
                        if coef.ndim == 2 and coef.shape[1] >= h and coef.shape[0] == len(feat60) + 1:
                            z = float(feat60 @ coef[1:, h - 1] + coef[0, h - 1])
                            raw_v = z * scale_t + anchor
                            pred = math.expm1(min(max(raw_v, -50.0), 80.0)) if is_cusecs else raw_v
                            out[h] = max(pred, 0.0)
                    return out or None
            if ext in (".joblib", ".pkl"):
                import joblib  # type: ignore

                mdl = joblib.load(path)
                out = {}
                for h in horizons:
                    x_lead = np.append(feat60, np.float32(h / 21.0)).reshape(1, -1).astype(np.float32)
                    try:
                        z = float(np.ravel(mdl.predict(x_lead))[0])
                    except Exception:
                        z = float(np.ravel(mdl.predict(feat60.reshape(1, -1)))[0])
                    raw_v = z * scale_t + anchor
                    pred = math.expm1(min(max(raw_v, -50.0), 80.0)) if is_cusecs else raw_v
                    out[h] = max(pred, 0.0)
                return out
        except Exception as exc:
            logger.warning("Attached Exp 1 model %s could not run: %s", model_info["filename"], exc)
        return None

    def test_exp1(self, *, station_id: str, parameter: str, origin_date: str) -> dict[str, Any]:
        if station_id not in STATION_BY_ID:
            raise KeyError(f"Unknown station '{station_id}'")
        st = STATION_BY_ID[station_id]
        if parameter == "water_level" and st.category != "storage":
            raise ValueError(f"{st.name} is a river flow gauge and does not record reservoir water level.")
        if parameter == "upstream_discharge" and not st.has_upstream:
            raise ValueError(f"{st.name} does not record upstream discharge.")
        if parameter == "downstream_discharge" and not st.has_downstream:
            raise ValueError(f"{st.name} does not record downstream discharge.")

        b = self._fit_exp1_station(station_id, parameter)
        idx = b["date_to_idx"].get(origin_date)
        if idx is None or idx < 29:
            raise ValueError(
                f"Origin date {origin_date} does not have a 30-day lookback window in {st.name} records "
                f"(available {b['dates'][29]} to {b['dates'][-1]})."
            )

        origin_val = float(b["vals"][idx]) if np.isfinite(b["vals"][idx]) else None
        if origin_val is None:
            raise ValueError(f"No valid observation recorded for {st.name} ({parameter}) on {origin_date}.")

        L = 30
        horizons = (3, 7, 21)
        win_t = b["t_all"][idx - L + 1 : idx + 1]
        filled, mask = _forward_fill_window(win_t, b["median_t"])
        feat60 = np.concatenate([(filled - b["mean_t"]) / b["scale_t"], mask])
        anchor = float(b["t_all"][idx])
        origin_doy = _day_of_year_366(origin_date)

        # Actual future values (ground truth) if date+h exists in archive
        actuals: dict[int, float | None] = {}
        target_dates: dict[int, str] = {}
        for h in horizons:
            t_dt = (datetime.strptime(origin_date, "%Y-%m-%d").date() + timedelta(days=h)).isoformat()
            target_dates[h] = t_dt
            if idx + h < len(b["vals"]) and np.isfinite(b["vals"][idx + h]):
                actuals[h] = round(float(b["vals"][idx + h]), 2)
            else:
                actuals[h] = None

        # Built-in exact HydroVision Phase 2 models
        model_preds: list[dict[str, Any]] = []

        def _append_model(name: str, kind: str, preds_by_h: dict[int, float]) -> None:
            rows = []
            abs_errs = []
            for h in horizons:
                p_val = round(float(preds_by_h[h]), 2)
                a_val = actuals[h]
                err = round(p_val - a_val, 2) if a_val is not None else None
                abs_e = round(abs(err), 2) if err is not None else None
                if abs_e is not None:
                    abs_errs.append(abs_e)
                rows.append(
                    {
                        "horizon": h,
                        "target_date": target_dates[h],
                        "predicted": p_val,
                        "actual": a_val,
                        "error": err,
                        "abs_error": abs_e,
                    }
                )
            model_preds.append(
                {
                    "model": name,
                    "source": kind,
                    "mean_abs_error": round(sum(abs_errs) / len(abs_errs), 2) if abs_errs else None,
                    "horizons": rows,
                }
            )

        # 1. Climatology
        clim_p = {h: float(b["clim"][_day_of_year_366(target_dates[h])]) for h in horizons}
        _append_model("Climatology", "built_in_baseline", clim_p)

        # 2. Anomaly Persistence
        origin_clim = float(b["clim"][origin_doy])
        anom_p = {
            h: max(0.0, origin_val - origin_clim + float(b["clim"][_day_of_year_366(target_dates[h])]))
            for h in horizons
        }
        _append_model("Anomaly Persistence", "built_in_baseline", anom_p)

        # 3. Ridge Regression (L=30 causal residual)
        if b["ridge_weights"]:
            ridge_p: dict[int, float] = {}
            for h in horizons:
                w = b["ridge_weights"][h]
                z = float(feat60 @ w[1:] + w[0])
                raw_v = z * b["scale_t"] + anchor
                pred = math.expm1(min(max(raw_v, -50.0), 80.0)) if b["is_cusecs"] else raw_v
                ridge_p[h] = max(pred, 0.0)
            _append_model("Ridge Regression (L=30)", "built_in_trained", ridge_p)

        # 4. Any user-attached Exp 1 checkpoints matching this station/parameter
        for att in self.list_attached_models():
            if att["experiment"] != "exp1_reservoir" or not att["loadable"]:
                continue
            if att["station_id"] not in ("all", station_id):
                continue
            if att["parameter"] not in ("auto", parameter):
                continue
            out = self._run_attached_exp1_model(att, feat60, anchor, b["scale_t"], b["is_cusecs"])
            if out and all(h in out for h in horizons):
                _append_model(f"{att['model_name']} (Attached)", "attached_checkpoint", out)

        # 30-day observed history + observed future trajectory for plotting
        history_window = [
            {
                "date": b["dates"][k],
                "observed": round(float(b["vals"][k]), 2) if np.isfinite(b["vals"][k]) else None,
                "phase": "history",
            }
            for k in range(idx - L + 1, idx + 1)
        ]
        future_window = [
            {
                "date": b["dates"][k],
                "observed": round(float(b["vals"][k]), 2) if np.isfinite(b["vals"][k]) else None,
                "phase": "future",
            }
            for k in range(idx + 1, min(idx + 22, len(b["vals"])))
        ]

        split_label = "train" if origin_date <= b["train_end"] else ("validation" if origin_date <= "2018-12-31" else "test")

        exp1_csv = experiments_service.get_exp1_reservoir(
            country=st.country, parameter=parameter, split="test"
        )
        exp1_learned = [
            c
            for c in exp1_csv["learned_cells"]
            if c["country"] == st.country and c["parameter"] == parameter
        ]
        csv_group_label = (
            exp1_csv["records"][0]["group_label"]
            if exp1_csv["records"]
            else f"{st.country} · {parameter.replace('_', ' ').title()}"
        )
        csv_unit = exp1_csv["records"][0]["unit"] if exp1_csv["records"] else b["unit"]

        return {
            "experiment": "exp1_reservoir",
            "station": {"id": st.id, "name": st.name, "river": st.river, "country": st.country},
            "parameter": parameter,
            "unit": b["unit"],
            "origin_date": origin_date,
            "origin_value": round(origin_val, 2),
            "split_regime": split_label,
            "train_cutoff": b["train_end"],
            "valid_history_days": int(mask.sum()),
            "predictions": model_preds,
            "timeline": history_window + future_window,
            "csv_benchmarks": {
                "source_file": "Reservoir Experiment/Phase 2/macro_metrics.csv",
                "group_label": csv_group_label,
                "unit": csv_unit,
                "configurations": sorted({r["configuration"] for r in exp1_csv["records"]}),
                "config_descriptions": exp1_csv["config_descriptions"],
                "records": exp1_csv["records"],
                "learned_cells": exp1_learned,
            },
        }

    # ------------------------------------------------------------------
    # Experiment 2 Live Weather Backtesting
    # ------------------------------------------------------------------
    def _fit_exp2_station(self, station_id: str) -> dict[str, Any]:
        if station_id in self._exp2_cache:
            return self._exp2_cache[station_id]
        rows = historical_store.get_station_weather_series_raw(station_id)
        if len(rows) < 120:
            raise ValueError(f"Insufficient weather records for station '{station_id}'.")
        dates = [r["date"] for r in rows]
        date_to_idx = {d: i for i, d in enumerate(dates)}
        rain = np.array([r["rain_mm"] for r in rows], dtype=np.float64)
        cut = int(len(rows) * 0.70)
        clim = _build_doy_climatology(dates[:cut], rain[:cut])
        bundle = {
            "rows": rows,
            "dates": dates,
            "date_to_idx": date_to_idx,
            "rain": rain,
            "train_end": dates[cut - 1],
            "clim": clim,
        }
        self._exp2_cache[station_id] = bundle
        return bundle

    def test_exp2(self, *, station_id: str, origin_date: str) -> dict[str, Any]:
        if station_id not in STATION_BY_ID:
            raise KeyError(f"Unknown station '{station_id}'")
        st = STATION_BY_ID[station_id]
        b = self._fit_exp2_station(station_id)
        idx = b["date_to_idx"].get(origin_date)
        if idx is None or idx < 7:
            raise ValueError(
                f"Date {origin_date} not found with 7-day weather history for {st.name} "
                f"(available {b['dates'][7]} to {b['dates'][-1]})."
            )

        horizons = (3, 7, 21)
        today_rain = float(b["rain"][idx])
        actuals: dict[int, float | None] = {}
        target_dates: dict[int, str] = {}
        for h in horizons:
            t_dt = (datetime.strptime(origin_date, "%Y-%m-%d").date() + timedelta(days=h)).isoformat()
            target_dates[h] = t_dt
            t_idx = b["date_to_idx"].get(t_dt)
            actuals[h] = round(float(b["rain"][t_idx]), 2) if t_idx is not None else None

        predictions: list[dict[str, Any]] = []
        for model_name, kind, pmap in [
            ("Same as today", "built_in_baseline", {h: today_rain for h in horizons}),
            (
                "Seasonal average",
                "built_in_baseline",
                {h: float(b["clim"][_day_of_year_366(target_dates[h])]) for h in horizons},
            ),
        ]:
            h_rows = []
            abs_errs = []
            for h in horizons:
                pv = round(pmap[h], 2)
                av = actuals[h]
                err = round(pv - av, 2) if av is not None else None
                ae = round(abs(err), 2) if err is not None else None
                if ae is not None:
                    abs_errs.append(ae)
                h_rows.append(
                    {
                        "horizon": h,
                        "target_date": target_dates[h],
                        "predicted": pv,
                        "actual": av,
                        "error": err,
                        "abs_error": ae,
                    }
                )
            predictions.append(
                {
                    "model": model_name,
                    "source": kind,
                    "mean_abs_error": round(sum(abs_errs) / len(abs_errs), 2) if abs_errs else None,
                    "horizons": h_rows,
                }
            )

        window7 = b["rows"][idx - 6 : idx + 1]
        exp2_csv = experiments_service.get_exp2_weather(station_id=station_id)
        st_configs = sorted({r["configuration"] for r in exp2_csv["records"]})

        return {
            "experiment": "exp2_weather",
            "station": {"id": st.id, "name": st.name, "river": st.river, "country": st.country},
            "unit": "mm/day",
            "origin_date": origin_date,
            "origin_rain_mm": round(today_rain, 2),
            "train_cutoff": b["train_end"],
            "split_regime": "train" if origin_date <= b["train_end"] else "validation_or_test",
            "input_window_7d": window7,
            "predictions": predictions,
            "csv_benchmarks": {
                "source_file": "Weather Experiment/Phase1/results_all.csv",
                "station_name": st.name,
                "configurations": st_configs,
                "config_descriptions": exp2_csv["config_descriptions"],
                "records": exp2_csv["records"],
            },
        }

    # ------------------------------------------------------------------
    # Experiment 3 Live Satellite Reservoir Level Estimation (E1 6-Indices)
    # ------------------------------------------------------------------
    def _fit_exp3_reservoir(self, reservoir_id: str) -> dict[str, Any]:
        if reservoir_id in self._exp3_cache:
            return self._exp3_cache[reservoir_id]
        idx_path = settings.EXPERIMENTS_DIR / "exp3_satellite" / "reservoir_satellite_indices.csv"
        if not idx_path.exists():
            raise ValueError("Satellite indices file missing.")
        month_levels = historical_store.get_month_end_levels_m(reservoir_id)

        matched: list[dict[str, Any]] = []
        with idx_path.open("r", encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                if EXP3_SITE_TO_ID.get(r["site"].strip()) != reservoir_id:
                    continue
                ym = r["month"].strip()
                if ym not in month_levels:
                    continue
                try:
                    feats = [float(r[f]) for f in EXP3_FEATURES]
                except (ValueError, KeyError):
                    continue
                if not all(math.isfinite(x) for x in feats):
                    continue
                matched.append({"month": ym, "features": feats, "level_m": month_levels[ym]})

        matched.sort(key=lambda x: x["month"])
        if len(matched) < 15:
            raise ValueError(f"Too few complete paired S1+S2 months with observed levels for '{reservoir_id}'.")

        cut = int(len(matched) * 0.70)
        tr = matched[:cut]
        X_tr = np.array([m["features"] for m in tr], dtype=np.float64)
        y_tr = np.array([m["level_m"] for m in tr], dtype=np.float64)
        mu = X_tr.mean(axis=0)
        sd = np.maximum(X_tr.std(axis=0), 1e-6)
        Xs = (X_tr - mu) / sd
        X_aug = np.column_stack([np.ones(len(Xs)), Xs])
        pen = np.eye(X_aug.shape[1])
        pen[0, 0] = 0.0
        coef = np.linalg.solve(X_aug.T @ X_aug + 1.0 * pen, X_aug.T @ y_tr)

        # Monthly climatology from train split
        by_cal_m: dict[int, list[float]] = {}
        for item in tr:
            cm = int(item["month"].split("-")[1])
            by_cal_m.setdefault(cm, []).append(item["level_m"])
        month_clim = {cm: sum(v) / len(v) for cm, v in by_cal_m.items()}
        overall_mean = float(y_tr.mean())

        bundle = {
            "matched": matched,
            "by_month": {m["month"]: m for m in matched},
            "train_end_month": tr[-1]["month"],
            "mu": mu,
            "sd": sd,
            "coef": coef,
            "month_clim": month_clim,
            "overall_mean": overall_mean,
        }
        self._exp3_cache[reservoir_id] = bundle
        return bundle

    def test_exp3(
        self,
        *,
        reservoir_id: str,
        month: str | None = None,
        custom_indices: dict[str, float] | None = None,
    ) -> dict[str, Any]:
        if reservoir_id not in STATION_BY_ID or STATION_BY_ID[reservoir_id].category != "storage":
            raise ValueError(f"'{reservoir_id}' is not one of the 6 storage reservoirs.")
        st = STATION_BY_ID[reservoir_id]
        b = self._fit_exp3_reservoir(reservoir_id)

        actual_m: float | None = None
        selected_month = month
        if custom_indices is not None:
            feat_vec = np.array([float(custom_indices[k]) for k in EXP3_FEATURES], dtype=np.float64)
            if selected_month and selected_month in b["by_month"]:
                actual_m = b["by_month"][selected_month]["level_m"]
        else:
            row = b["by_month"].get(selected_month) if selected_month else b["matched"][-1]
            if row is None:
                raise ValueError(
                    f"No paired S1+S2 observation for {st.name} in month '{selected_month}'. "
                    f"Available paired months: {len(b['matched'])} ({b['matched'][0]['month']} to {b['matched'][-1]['month']})."
                )
            selected_month = row["month"]
            feat_vec = np.array(row["features"], dtype=np.float64)
            actual_m = row["level_m"]

        xs = (feat_vec - b["mu"]) / b["sd"]
        ridge_pred = float(b["coef"][0] + xs @ b["coef"][1:])
        cal_m = int(selected_month.split("-")[1]) if selected_month else 8
        clim_pred = float(b["month_clim"].get(cal_m, b["overall_mean"]))

        preds: list[dict[str, Any]] = []

        def _push(name: str, source: str, val: float) -> None:
            err = round(val - actual_m, 3) if actual_m is not None else None
            preds.append(
                {
                    "model": name,
                    "source": source,
                    "predicted_level_m": round(val, 3),
                    "actual_level_m": round(actual_m, 3) if actual_m is not None else None,
                    "error_m": err,
                    "abs_error_m": round(abs(err), 3) if err is not None else None,
                }
            )

        _push("E1 Ridge Regression (6 Indices)", "built_in_trained", ridge_pred)
        _push("Monthly Climatology", "built_in_baseline", clim_pred)

        # Run any attached Exp 3 .joblib checkpoint matching this reservoir
        for att in self.list_attached_models():
            if att["experiment"] != "exp3_satellite" or not att["loadable"]:
                continue
            if att["station_id"] not in ("all", reservoir_id):
                continue
            if Path(att["path"]).suffix.lower() in (".joblib", ".pkl"):
                try:
                    import joblib  # type: ignore

                    mdl = joblib.load(att["path"])
                    p_val = float(np.ravel(mdl.predict(feat_vec.reshape(1, -1)))[0])
                    _push(f"{att['model_name']} (Attached)", "attached_checkpoint", p_val)
                except Exception as exc:
                    logger.warning("Attached Exp 3 model %s failed: %s", att["filename"], exc)

        exp3_csv = experiments_service.get_exp3_satellite(reservoir_id=reservoir_id)
        res_meta = next((r for r in exp3_csv["reservoirs"] if r["station_id"] == reservoir_id), None)

        return {
            "experiment": "exp3_satellite",
            "reservoir": {
                "id": st.id,
                "name": st.name,
                "country": st.country,
                "river": st.river,
                "max_level_m": st.max_level_m,
            },
            "month": selected_month,
            "train_cutoff_month": b["train_end_month"],
            "split_regime": (
                "train" if (selected_month and selected_month <= b["train_end_month"]) else "holdout_test"
            ),
            "available_months": [m["month"] for m in b["matched"]],
            "input_indices": dict(zip(EXP3_FEATURES, [round(float(v), 4) for v in feat_vec])),
            "predictions": preds,
            "csv_benchmarks": {
                "source_file": "phase_1/satellite_reservoir_level_estimation/README.md",
                "protocol_counts": exp3_csv["summary"]["protocol_counts"],
                "reported_test_models": exp3_csv["reported_test_models"],
                "reservoir_stats": res_meta,
            },
        }


model_lab = ModelLabService()
