"""Real HydroVision Experiment Results Service.

Reads all three completed HydroVision experiments directly from genuine CSV and Markdown
artifacts under data/experiments/ (cloned from Hanzla2005/HydroVision). Zero hardcoded metrics.
"""

from __future__ import annotations

import csv
import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from backend.basin_network import BASIN_STATIONS, STATION_BY_ID
from backend.config import settings
from backend.historical_store import historical_store

EXP2_STATION_TO_ID: dict[str, str] = {
    "Tarbela_Dam": "tarbela",
    "Nowshera_Kabul": "nowshera",
    "Kalabagh_Dam": "kalabagh",
    "Chashma_Barrage": "chashma",
    "Taunsa_Barrage": "taunsa",
    "Guddu_Barrage": "guddu",
    "Sukkur_Barrage": "sukkur",
    "Kotri_Barrage": "kotri",
    "Mangla_Dam": "mangla",
    "Rasul_Barrage": "rasul",
    "Marala_Headworks": "marala",
    "Qadirabad_Headworks": "qadirabad",
    "Trimmu_Headworks": "trimmu",
    "Panjnad_Headworks": "panjnad",
    "Balloki_Headworks": "balloki",
    "Sidhnai_Headworks": "sidhnai",
    "Sulemanki_Headworks": "sulemanki",
    "Islam_Barrage": "islam",
    "Gobind_Ranjit_Sagar_Dam": "gobind_sagar_bhakra",
    "Pong_Dam": "pong",
    "Thein_Ranjit_Sagar_Dam": "thein_ranjit_sagar",
}

EXP3_SITE_TO_ID: dict[str, str] = {
    "Tarbela": "tarbela",
    "Mangla": "mangla",
    "Chashma": "chashma",
    "GobindSagar": "gobind_sagar_bhakra",
    "Pong": "pong",
    "RanjitSagar": "thein_ranjit_sagar",
}

EXP1_CONFIG_INFO: dict[str, str] = {
    "C1": "All-month chronological own history (Train 1982–2012 PK / 2001–2015 IN, Val 2013–2018 / 2016–2018, Test 2019–2025 / 2019–2022)",
    "C2": "Strict June–September monsoon windows only",
    "C3": "Upstream-aware 20-edge basin graph with 1-day availability lag",
    "C4": "Training-only extreme-event label weights (1/3/5 at station q90/q95)",
}

EXP2_CONFIG_INFO: dict[str, str] = {
    "1 Standard": "All-month chronological 70% / 15% / 15% split",
    "2 Monsoon": "June–September monsoon months only, chronological split",
    "3 Upstream": "Adds upstream station rain and temperature (17 stations with upstream gauges)",
    "4 Flood": "Flood-year holdout test on 2020 and 2025",
}


def _to_float(val: str | None) -> float | None:
    if val is None:
        return None
    s = val.strip()
    if not s or s.lower() in ("nan", "none", "null", ""):
        return None
    try:
        x = float(s)
        return None if (math.isnan(x) or math.isinf(x)) else x
    except ValueError:
        return None


def _to_int(val: str | None) -> int | None:
    f = _to_float(val)
    return int(round(f)) if f is not None else None


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _parse_markdown_table(md_text: str, required_col: str) -> list[dict[str, str]]:
    """Parse a markdown table containing required_col directly from README.md."""
    lines = md_text.splitlines()
    for idx, line in enumerate(lines):
        if "|" in line and required_col in line and idx + 1 < len(lines) and "---" in lines[idx + 1]:
            headers = [c.strip() for c in line.strip().strip("|").split("|")]
            rows: list[dict[str, str]] = []
            for row_line in lines[idx + 2 :]:
                s = row_line.strip()
                if not s.startswith("|"):
                    break
                vals = [c.strip() for c in s.strip("|").split("|")]
                if len(vals) == len(headers):
                    rows.append(dict(zip(headers, vals)))
            return rows
    return []


class ExperimentsService:
    """Live parser for all 3 HydroVision research experiments."""

    def __init__(self, exp_dir: Path | None = None) -> None:
        self.exp_dir = exp_dir or settings.EXPERIMENTS_DIR
        self._exp1_macro_cache: list[dict[str, Any]] | None = None
        self._exp1_learned_cache: list[dict[str, Any]] | None = None
        self._exp1_grid_cache: list[dict[str, Any]] | None = None
        self._exp2_rows_cache: list[dict[str, Any]] | None = None

    # ------------------------------------------------------------------
    # Experiment 1: Reservoir Flow & Level Forecast (Phase 2)
    # ------------------------------------------------------------------
    def _load_exp1_macro(self) -> list[dict[str, Any]]:
        if self._exp1_macro_cache is not None:
            return self._exp1_macro_cache
        raw = _read_csv(self.exp_dir / "exp1_reservoir" / "macro_metrics.csv")
        parsed: list[dict[str, Any]] = []
        for r in raw:
            parsed.append(
                {
                    "configuration": r["configuration"],
                    "country": r["country"],
                    "parameter": r["parameter"],
                    "group_key": f"{r['country']}__{r['parameter']}",
                    "group_label": f"{r['country']} — {r['parameter'].replace('_', ' ').title()}",
                    "unit": "m" if r["parameter"] == "water_level" else "cusecs",
                    "model": r["model"],
                    "split": r["split"],
                    "horizon": int(r["horizon"]),
                    "mae": _to_float(r.get("MAE")),
                    "rmse": _to_float(r.get("RMSE")),
                    "nmae_pct": _to_float(r.get("NMAE_pct")),
                    "kge": _to_float(r.get("KGE")),
                    "high_flow_mae": _to_float(r.get("High_Flow_MAE")),
                    "n": _to_int(r.get("n")),
                    "n_high": _to_int(r.get("n_high")),
                    "negative_predictions": _to_int(r.get("negative_predictions")),
                    "stations": _to_int(r.get("station")),
                }
            )
        self._exp1_macro_cache = parsed
        return parsed

    def _load_exp1_learned(self) -> list[dict[str, Any]]:
        if self._exp1_learned_cache is not None:
            return self._exp1_learned_cache
        raw = _read_csv(self.exp_dir / "exp1_reservoir" / "learned_status.csv")
        parsed = [
            {
                "configuration": r["configuration"],
                "country": r["country"],
                "parameter": r["parameter"],
                "model": r["model"],
                "train_used": _to_int(r.get("train_used")),
                "validation_origins": _to_int(r.get("validation_origins")),
                "test_origins": _to_int(r.get("test_origins")),
                "status": r.get("status"),
                "selected_parameters": r.get("selected_parameters"),
                "validation_scaled_mae": _to_float(r.get("validation_scaled_MAE")),
                "seconds": _to_float(r.get("seconds")),
            }
            for r in raw
        ]
        self._exp1_learned_cache = parsed
        return parsed

    def _load_exp1_grid(self) -> list[dict[str, Any]]:
        if self._exp1_grid_cache is not None:
            return self._exp1_grid_cache
        raw = _read_csv(self.exp_dir / "exp1_reservoir" / "grid_search.csv")
        self._exp1_grid_cache = raw
        return raw

    def get_exp1_reservoir(
        self,
        *,
        configuration: str | None = None,
        country: str | None = None,
        parameter: str | None = None,
        split: str = "test",
        horizon: int | None = None,
    ) -> dict[str, Any]:
        all_rows = self._load_exp1_macro()
        learned = self._load_exp1_learned()
        grid = self._load_exp1_grid()

        # Compute global test winner counts across all 48 (config, group, horizon) cells
        test_cells: dict[tuple[str, str, str, int], list[dict[str, Any]]] = defaultdict(list)
        for row in all_rows:
            if row["split"] == "test" and row["mae"] is not None:
                test_cells[(row["configuration"], row["country"], row["parameter"], row["horizon"])].append(row)

        winner_counts: dict[str, int] = defaultdict(int)
        c1_day21_winners: list[dict[str, Any]] = []
        for (cfg, cty, param, h), entries in sorted(test_cells.items()):
            best = min(entries, key=lambda x: x["mae"])
            winner_counts[best["model"]] += 1
            if cfg == "C1" and h == 21:
                c1_day21_winners.append(best)

        filtered = [
            r
            for r in all_rows
            if (not configuration or r["configuration"] == configuration)
            and (not country or r["country"] == country)
            and (not parameter or r["parameter"] == parameter)
            and (not split or split == "all" or r["split"] == split)
            and (horizon is None or r["horizon"] == horizon)
        ]

        # Order models cleanly: Baselines -> ML -> DL
        model_order = [
            "Climatology",
            "Anomaly Persistence",
            "Ridge Regression",
            "LightGBM",
            "XGBoost",
            "LSTM",
            "N-BEATS",
        ]
        filtered.sort(
            key=lambda x: (
                x["configuration"],
                x["country"],
                x["parameter"],
                x["horizon"],
                model_order.index(x["model"]) if x["model"] in model_order else 99,
            )
        )

        # C4 vs C1 high-tail comparison computed directly from CSV
        c1_lookup = {
            (r["country"], r["parameter"], r["model"], r["horizon"]): r
            for r in all_rows
            if r["split"] == "test" and r["configuration"] == "C1"
        }
        c4_tail_improved = 0
        c4_overall_improved = 0
        c4_total_compared = 0
        for r in all_rows:
            if r["split"] != "test" or r["configuration"] != "C4":
                continue
            if r["model"] in ("Climatology", "Anomaly Persistence"):
                continue
            ref = c1_lookup.get((r["country"], r["parameter"], r["model"], r["horizon"]))
            if not ref or r["high_flow_mae"] is None or ref["high_flow_mae"] is None:
                continue
            c4_total_compared += 1
            if r["high_flow_mae"] < ref["high_flow_mae"]:
                c4_tail_improved += 1
            if r["mae"] is not None and ref["mae"] is not None and r["mae"] < ref["mae"]:
                c4_overall_improved += 1

        report_pdf = self.exp_dir / "exp1_reservoir" / "HydroVision_Phase_2_Experiment_Report.pdf"

        return {
            "experiment_id": "exp1_reservoir",
            "title": "Experiment 1 — Reservoir Water-Level & River-Discharge Forecasting (Phase 2)",
            "source_path": "Reservoir Experiment/Phase 2",
            "summary": {
                "total_macro_records": len(all_rows),
                "total_grid_trials": len(grid),
                "completed_ml_dl_cells": len(learned),
                "total_test_comparisons": len(test_cells),
                "configurations": sorted({r["configuration"] for r in all_rows}),
                "models": [m for m in model_order if any(r["model"] == m for r in all_rows)],
                "horizons": sorted({r["horizon"] for r in all_rows}),
                "groups": sorted(
                    {
                        (r["country"], r["parameter"], r["group_label"], r["unit"])
                        for r in all_rows
                    }
                ),
                "test_mae_win_counts": dict(sorted(winner_counts.items(), key=lambda kv: -kv[1])),
                "c1_day21_best": c1_day21_winners,
                "c4_vs_c1": {
                    "compared": c4_total_compared,
                    "high_tail_mae_improved": c4_tail_improved,
                    "overall_mae_improved": c4_overall_improved,
                },
                "has_pdf_report": report_pdf.exists(),
            },
            "config_descriptions": EXP1_CONFIG_INFO,
            "records": filtered,
            "learned_cells": learned,
        }

    # ------------------------------------------------------------------
    # Experiment 2: Weather / Rainfall Forecasting (Phase 1)
    # ------------------------------------------------------------------
    def _load_exp2_rows(self) -> list[dict[str, Any]]:
        if self._exp2_rows_cache is not None:
            return self._exp2_rows_cache
        raw = _read_csv(self.exp_dir / "exp2_weather" / "results_all.csv")
        parsed: list[dict[str, Any]] = []
        for r in raw:
            st_key = r["Station"].strip()
            st_id = EXP2_STATION_TO_ID.get(st_key)
            st_obj = STATION_BY_ID.get(st_id) if st_id else None
            river_group = (
                "India-side Dams"
                if st_obj and st_obj.country == "India"
                else (st_obj.river if st_obj else "Other")
            )
            parsed.append(
                {
                    "configuration": r["Config"].strip(),
                    "station_raw": st_key,
                    "station_id": st_id,
                    "station_name": st_obj.name if st_obj else st_key.replace("_", " "),
                    "river": st_obj.river if st_obj else "Unknown",
                    "river_group": river_group,
                    "country": st_obj.country if st_obj else "Unknown",
                    "horizon": int(r["Days"]),
                    "model": r["Model"].strip(),
                    "rmse": _to_float(r.get("RMSE")),
                    "mae": _to_float(r.get("MAE")),
                    "nse": _to_float(r.get("NSE")),
                    "correlation": _to_float(r.get("Correlation")),
                    "bias_pct": _to_float(r.get("Bias_pct")),
                }
            )
        self._exp2_rows_cache = parsed
        return parsed

    def get_exp2_weather(
        self,
        *,
        configuration: str | None = None,
        horizon: int | None = None,
        station_id: str | None = None,
    ) -> dict[str, Any]:
        all_rows = self._load_exp2_rows()
        dl_models = ("LSTM", "Attention", "GRU")
        all_models = ["Same as today", "Seasonal average", "LSTM", "Attention", "GRU"]

        # Group by (config, station_raw, horizon) to compute genuine % gain vs Seasonal average
        cases: dict[tuple[str, str, int], dict[str, dict[str, Any]]] = defaultdict(dict)
        for row in all_rows:
            cases[(row["configuration"], row["station_raw"], row["horizon"])][row["model"]] = row

        lowest_rmse_wins: dict[str, int] = defaultdict(int)
        dl_beats_baselines_by_h: dict[int, list[int]] = defaultdict(lambda: [0, 0])
        gain_by_horizon: dict[int, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
        gain_by_river: dict[str, list[float]] = defaultdict(list)
        gain_by_station: dict[str, list[float]] = defaultdict(list)
        model_metric_sums: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))

        for (_, st_raw, h), mmap in cases.items():
            valid_entries = [m for m in mmap.values() if m["rmse"] is not None]
            if not valid_entries:
                continue
            best_overall = min(valid_entries, key=lambda x: x["rmse"])
            lowest_rmse_wins[best_overall["model"]] += 1

            seas = mmap.get("Seasonal average")
            today = mmap.get("Same as today")
            dl_entries = [mmap[m] for m in dl_models if m in mmap and mmap[m]["rmse"] is not None]
            if seas and seas["rmse"] and dl_entries:
                best_dl = min(dl_entries, key=lambda x: x["rmse"])
                base_min = min(
                    [v["rmse"] for v in (seas, today) if v and v["rmse"] is not None]
                )
                dl_beats_baselines_by_h[h][1] += 1
                if best_dl["rmse"] < base_min:
                    dl_beats_baselines_by_h[h][0] += 1

                for m_name in dl_models:
                    if m_name in mmap and mmap[m_name]["rmse"] is not None:
                        pct = 100.0 * (1.0 - mmap[m_name]["rmse"] / seas["rmse"])
                        gain_by_horizon[h][m_name].append(pct)

                best_pct = 100.0 * (1.0 - best_dl["rmse"] / seas["rmse"])
                gain_by_river[best_dl["river_group"]].append(best_pct)
                gain_by_station[best_dl["station_name"]].append(best_pct)

            for m_name, m_row in mmap.items():
                for k in ("rmse", "mae", "nse", "correlation", "bias_pct"):
                    if m_row[k] is not None:
                        model_metric_sums[m_name][k].append(m_row[k])

        horizon_gain_table = []
        for h in sorted(gain_by_horizon.keys()):
            item: dict[str, Any] = {
                "horizon": h,
                "dl_beat_baselines": dl_beats_baselines_by_h[h][0],
                "total_cases": dl_beats_baselines_by_h[h][1],
            }
            for m_name in dl_models:
                vals = gain_by_horizon[h].get(m_name, [])
                item[m_name] = round(sum(vals) / len(vals), 2) if vals else None
            horizon_gain_table.append(item)

        river_gain_table = sorted(
            [
                {
                    "river_group": rg,
                    "avg_rmse_gain_pct": round(sum(vals) / len(vals), 2),
                    "cases": len(vals),
                }
                for rg, vals in gain_by_river.items()
                if vals
            ],
            key=lambda x: -x["avg_rmse_gain_pct"],
        )

        model_averages = []
        for m_name in all_models:
            ms = model_metric_sums.get(m_name)
            if not ms:
                continue
            model_averages.append(
                {
                    "model": m_name,
                    "wins": lowest_rmse_wins.get(m_name, 0),
                    "avg_rmse": round(sum(ms["rmse"]) / len(ms["rmse"]), 3) if ms["rmse"] else None,
                    "avg_mae": round(sum(ms["mae"]) / len(ms["mae"]), 3) if ms["mae"] else None,
                    "avg_nse": round(sum(ms["nse"]) / len(ms["nse"]), 4) if ms["nse"] else None,
                    "avg_correlation": round(sum(ms["correlation"]) / len(ms["correlation"]), 4) if ms["correlation"] else None,
                    "avg_bias_pct": round(sum(ms["bias_pct"]) / len(ms["bias_pct"]), 2) if ms["bias_pct"] else None,
                }
            )

        filtered = [
            r
            for r in all_rows
            if (not configuration or r["configuration"] == configuration)
            and (horizon is None or r["horizon"] == horizon)
            and (not station_id or r["station_id"] == station_id)
        ]

        # Aggregated chart series for the active filter slice (averaged across selected stations)
        slice_by_model: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
        for r in filtered:
            for k in ("rmse", "mae", "nse", "correlation", "bias_pct"):
                if r[k] is not None:
                    slice_by_model[r["model"]][k].append(r[k])
        slice_comparison = [
            {
                "model": m,
                "rmse": round(sum(slice_by_model[m]["rmse"]) / len(slice_by_model[m]["rmse"]), 3)
                if slice_by_model[m]["rmse"]
                else None,
                "mae": round(sum(slice_by_model[m]["mae"]) / len(slice_by_model[m]["mae"]), 3)
                if slice_by_model[m]["mae"]
                else None,
                "nse": round(sum(slice_by_model[m]["nse"]) / len(slice_by_model[m]["nse"]), 4)
                if slice_by_model[m]["nse"]
                else None,
                "correlation": round(
                    sum(slice_by_model[m]["correlation"]) / len(slice_by_model[m]["correlation"]), 4
                )
                if slice_by_model[m]["correlation"]
                else None,
                "bias_pct": round(
                    sum(slice_by_model[m]["bias_pct"]) / len(slice_by_model[m]["bias_pct"]), 2
                )
                if slice_by_model[m]["bias_pct"]
                else None,
            }
            for m in all_models
            if m in slice_by_model
        ]

        total_dl_beats = sum(v[0] for v in dl_beats_baselines_by_h.values())
        total_cases_count = sum(v[1] for v in dl_beats_baselines_by_h.values())

        return {
            "experiment_id": "exp2_weather",
            "title": "Experiment 2 — Daily Rainfall Forecasting Across All 21 Basin Stations (Phase 1)",
            "source_path": "Weather Experiment/Phase1",
            "summary": {
                "total_records": len(all_rows),
                "total_cases": total_cases_count,
                "dl_beat_both_baselines": total_dl_beats,
                "stations_count": len({r["station_raw"] for r in all_rows}),
                "configurations": sorted({r["configuration"] for r in all_rows}),
                "horizons": sorted({r["horizon"] for r in all_rows}),
                "models": all_models,
                "lowest_rmse_wins": dict(sorted(lowest_rmse_wins.items(), key=lambda kv: -kv[1])),
            },
            "config_descriptions": EXP2_CONFIG_INFO,
            "horizon_gain_vs_seasonal": horizon_gain_table,
            "river_gain_vs_seasonal": river_gain_table,
            "model_averages": model_averages,
            "slice_comparison": slice_comparison,
            "records": filtered,
        }

    # ------------------------------------------------------------------
    # Experiment 3: Satellite-Based Reservoir Level Estimation
    # ------------------------------------------------------------------
    def get_exp3_satellite(self, *, reservoir_id: str | None = None) -> dict[str, Any]:
        readme_path = self.exp_dir / "exp3_satellite" / "README.md"
        hyper_path = self.exp_dir / "exp3_satellite" / "hyperparameters.md"
        indices_path = self.exp_dir / "exp3_satellite" / "reservoir_satellite_indices.csv"
        quality_path = self.exp_dir / "exp3_satellite" / "quality_log.csv"

        md_text = readme_path.read_text(encoding="utf-8") if readme_path.exists() else ""
        hyper_text = hyper_path.read_text(encoding="utf-8") if hyper_path.exists() else ""

        raw_table = _parse_markdown_table(md_text, "MAE (m)")
        reported_models = [
            {
                "configuration": r.get("Configuration", ""),
                "model": r.get("Model", ""),
                "mae_m": _to_float(r.get("MAE (m)")),
                "rmse_m": _to_float(r.get("RMSE (m)")),
                "r2": _to_float(r.get("R²") or r.get("R2")),
                "nrmse_pct": _to_float(r.get("NRMSE (%)")),
                "bias_m": _to_float(r.get("Bias (m)")),
                "skill": _to_float(r.get("Skill")),
            }
            for r in raw_table
        ]

        hyper_table = _parse_markdown_table(hyper_text, "Search space")

        # Parse real monthly satellite indices & join live with SQLite month-end reservoir levels (m)!
        idx_rows = _read_csv(indices_path)
        month_end_cache: dict[str, dict[str, float]] = {}
        reservoir_stats: dict[str, dict[str, Any]] = {}
        matched_series: list[dict[str, Any]] = []

        for r in idx_rows:
            site_name = r["site"].strip()
            st_id = EXP3_SITE_TO_ID.get(site_name)
            if not st_id:
                continue
            if st_id not in month_end_cache:
                month_end_cache[st_id] = historical_store.get_month_end_levels_m(st_id)
            st_obj = STATION_BY_ID[st_id]
            ym = r["month"].strip()
            obs_lvl = month_end_cache[st_id].get(ym)

            s1_ok = r.get("S1_status", "").strip() == "PASS"
            s2_ok = r.get("S2_status", "").strip() == "PASS"
            both_ok = s1_ok and s2_ok

            if st_id not in reservoir_stats:
                reservoir_stats[st_id] = {
                    "station_id": st_id,
                    "site_key": site_name,
                    "name": st_obj.name,
                    "country": st_obj.country,
                    "river": st_obj.river,
                    "max_level_m": st_obj.max_level_m,
                    "total_months": 0,
                    "s1_pass": 0,
                    "s2_pass": 0,
                    "paired_pass": 0,
                    "paired_with_ground_truth": 0,
                }
            rs = reservoir_stats[st_id]
            rs["total_months"] += 1
            if s1_ok:
                rs["s1_pass"] += 1
            if s2_ok:
                rs["s2_pass"] += 1
            if both_ok:
                rs["paired_pass"] += 1
                if obs_lvl is not None:
                    rs["paired_with_ground_truth"] += 1

            if reservoir_id and st_id != reservoir_id:
                continue

            matched_series.append(
                {
                    "station_id": st_id,
                    "site_key": site_name,
                    "reservoir_name": st_obj.name,
                    "month": ym,
                    "s1_status": r.get("S1_status", "").strip() or "MISSING",
                    "s2_status": r.get("S2_status", "").strip() or "MISSING",
                    "s1_vv": _to_float(r.get("S1_VV")),
                    "s1_vh": _to_float(r.get("S1_VH")),
                    "s1_water_area_km2": _to_float(r.get("S1_water_area_km2")),
                    "s2_ndwi": _to_float(r.get("S2_NDWI")),
                    "s2_mndwi": _to_float(r.get("S2_MNDWI")),
                    "s2_water_area_km2": _to_float(r.get("S2_water_area_km2")),
                    "observed_level_m": round(obs_lvl, 3) if obs_lvl is not None else None,
                    "both_sensors_pass": both_ok,
                }
            )

        quality_rows = _read_csv(quality_path)
        quality_summary: dict[str, int] = defaultdict(int)
        for qr in quality_rows:
            quality_summary[qr.get("status", "UNKNOWN").strip() or "UNKNOWN"] += 1

        # Extract split note from README if present
        split_match = re.search(
            r"(\d+)\s+samples.*?(\d+)\s+training,\s+(\d+)\s+validation\s+and\s+(\d+)\s+test",
            md_text,
        )
        protocol_counts = (
            {
                "common_samples": int(split_match.group(1)),
                "train": int(split_match.group(2)),
                "validation": int(split_match.group(3)),
                "test": int(split_match.group(4)),
            }
            if split_match
            else None
        )

        # Pick default reservoir if none selected so UI chart isn't mixed across 6 scales
        selected_res_id = reservoir_id or "tarbela"
        if not reservoir_id:
            matched_series = [m for m in matched_series if m["station_id"] == selected_res_id]

        return {
            "experiment_id": "exp3_satellite",
            "title": "Experiment 3 — Satellite-Based Reservoir Water Level Estimation (Sentinel-1 + Sentinel-2)",
            "source_path": "phase_1/satellite_reservoir_level_estimation",
            "summary": {
                "total_index_months": len(idx_rows),
                "total_quality_log_entries": len(quality_rows),
                "quality_status_counts": dict(quality_summary),
                "reservoirs_count": len(reservoir_stats),
                "protocol_counts": protocol_counts,
                "input_configurations": {
                    "E1": "6 Numerical Indices (S1 VV, S1 VH, S1 Water Area, S2 NDWI, S2 MNDWI, S2 Water Area)",
                    "E2": "Paired 256×256 Sentinel-1 SAR & Sentinel-2 Optical Imagery (ResNet-18 + 16 PCA / DualCNN)",
                    "E3": "Multimodal Fusion: 16 ResNet-18 Image PCA Components + 6 Satellite Indices (or FusionCNN)",
                },
                "reproducibility_note": (
                    "Reported test metrics are parsed directly from phase_1/satellite_reservoir_level_estimation/README.md. "
                    "Monthly satellite indices are joined live with observed month-end levels from the 21-point SQLite database."
                ),
            },
            "selected_reservoir_id": selected_res_id,
            "reservoirs": list(reservoir_stats.values()),
            "reported_test_models": reported_models,
            "hyperparameters": hyper_table,
            "satellite_series": matched_series,
        }

    def get_overview(self) -> dict[str, Any]:
        e1 = self.get_exp1_reservoir(configuration="C1", split="test", horizon=21)
        e2 = self.get_exp2_weather()
        e3 = self.get_exp3_satellite(reservoir_id="tarbela")

        best_e3 = None
        valid_e3 = [m for m in e3["reported_test_models"] if m["mae_m"] is not None]
        if valid_e3:
            best_e3 = min(valid_e3, key=lambda x: x["mae_m"])

        return {
            "repository": "https://github.com/Hanzla2005/HydroVision",
            "experiments": [
                {
                    "id": "exp1_reservoir",
                    "name": "Exp 1: Reservoir Flow & Level Forecast",
                    "phase": "Phase 2 (21 Stations)",
                    "records_count": e1["summary"]["total_macro_records"],
                    "models_count": len(e1["summary"]["models"]),
                    "headline": (
                        f"LightGBM lowest test MAE in {e1['summary']['test_mae_win_counts'].get('LightGBM', 0)}/"
                        f"{e1['summary']['total_test_comparisons']} cells; "
                        f"{e1['summary']['total_grid_trials']} grid-search trials"
                    ),
                },
                {
                    "id": "exp2_weather",
                    "name": "Exp 2: Daily Rainfall Forecast",
                    "phase": "Phase 1 (21 Stations)",
                    "records_count": e2["summary"]["total_records"],
                    "models_count": len(e2["summary"]["models"]),
                    "headline": (
                        f"Deep learning beat both baselines in {e2['summary']['dl_beat_both_baselines']}/"
                        f"{e2['summary']['total_cases']} station/config/horizon cases"
                    ),
                },
                {
                    "id": "exp3_satellite",
                    "name": "Exp 3: Satellite Reservoir Level Estimation",
                    "phase": "Phase 1 (6 Storage Reservoirs)",
                    "records_count": e3["summary"]["total_index_months"],
                    "models_count": len(e3["reported_test_models"]),
                    "headline": (
                        f"Best test model: {best_e3['configuration']} {best_e3['model']} "
                        f"(MAE {best_e3['mae_m']:.3f} m, R² {best_e3['r2']:.3f})"
                        if best_e3
                        else "Satellite indices ready"
                    ),
                },
            ],
        }


experiments_service = ExperimentsService()
