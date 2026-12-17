"""End-to-end automated tests for HydroVision 21-point network, real experiments, and Model Lab."""

from __future__ import annotations

import io
import numpy as np
from fastapi.testclient import TestClient

from backend.main import app


def test_health_and_21_station_network() -> None:
    with TestClient(app) as client:
        h = client.get("/api/health")
        assert h.status_code == 200
        hb = h.json()
        assert hb["status"] == "healthy"
        assert hb["total_stations"] == 21
        assert hb["pakistan_points"] == 18
        assert hb["india_points"] == 3
        assert hb["weather_points"] == 21
        assert hb["total_hydro_rows"] > 280_000
        assert hb["total_weather_rows"] > 310_000

        net = client.get("/api/network")
        assert net.status_code == 200
        nb = net.json()
        assert nb["summary"]["total_points"] == 21
        assert nb["summary"]["pakistan_points"] == 18
        assert nb["summary"]["india_points"] == 3
        assert nb["summary"]["storage_total"] == 6
        assert nb["summary"]["pass_through_total"] == 15
        assert len(nb["stations"]) == 21
        assert len(nb["segments"]) == 20

        stations = {s["id"]: s for s in nb["stations"]}
        assert "nowshera" in stations
        assert stations["nowshera"]["river"] == "Kabul"
        assert stations["nowshera"]["has_upstream"] is False
        assert stations["nowshera"]["has_downstream"] is True

        tr = client.get("/api/network/trace/nowshera")
        assert tr.status_code == 200
        assert tr.json()["downstream_ids"] == ["kalabagh", "chashma", "taunsa", "guddu", "sukkur", "kotri"]

        tr_kotri = client.get("/api/network/trace/kotri")
        assert tr_kotri.status_code == 200
        assert len(tr_kotri.json()["upstream_ids"]) == 20

        # Strictly 21 monitored stations only (no extra unmonitored points)
        assert "reference_points" not in nb
        assert "context_segments" not in nb

        assert client.get("/api/network/trace/thein_ranjit_sagar").json()["downstream_ids"] == [
            "balloki", "sidhnai", "panjnad", "guddu", "sukkur", "kotri"
        ]
        assert client.get("/api/network/trace/pong").json()["downstream_ids"] == [
            "sulemanki", "islam", "panjnad", "guddu", "sukkur", "kotri"
        ]
        assert client.get("/api/network/trace/gobind_sagar_bhakra").json()["downstream_ids"] == [
            "sulemanki", "islam", "panjnad", "guddu", "sukkur", "kotri"
        ]


def test_historical_21_stations_including_nowshera() -> None:
    with TestClient(app) as client:
        s = client.get("/api/historical/summary")
        assert s.status_code == 200
        sb = s.json()
        assert sb["total_stations"] == 21
        assert sb["pakistan_ffc"]["points"] == 18
        assert sb["india_cwc"]["points"] == 3
        assert sb["weather"]["points"] == 21

        snap = client.get("/api/historical/snapshot?date=2010-08-09")
        assert snap.status_code == 200
        sn = snap.json()
        assert len(sn["stations"]) == 21
        by_id = {x["id"]: x for x in sn["stations"]}

        # Nowshera has D/S only + real weather (T2M ~27.6C, RH2M ~79.1%)
        nw = by_id["nowshera"]
        assert nw["us_cusecs"] is None
        assert nw["ds_cusecs"] is not None and nw["ds_cusecs"] > 200_000
        assert nw["flood_status"] == "Very High Flood"
        assert nw["weather"]["t2m_c"] is not None and 15.0 < nw["weather"]["t2m_c"] < 42.0
        assert nw["weather"]["rh2m_pct"] is not None and 40.0 < nw["weather"]["rh2m_pct"] < 100.0

        # Guddu & India reservoirs (India CWC is level-only, never fabricated as a PMD flood tier)
        assert by_id["guddu"]["us_cusecs"] > 1_000_000
        assert by_id["guddu"]["flood_status"] == "Exceptionally High"
        assert by_id["gobind_sagar_bhakra"]["level_m"] is not None
        assert by_id["gobind_sagar_bhakra"]["flood_status"] == "Level Only (CWC)"
        assert by_id["pong"]["flood_status"] == "Level Only (CWC)"
        assert by_id["thein_ranjit_sagar"]["flood_status"] == "Level Only (CWC)"

        peaks = client.get("/api/historical/peaks")
        assert peaks.status_code == 200
        assert len(peaks.json()["stations"]) == 21


def test_real_hydrovision_experiments_1_2_3() -> None:
    with TestClient(app) as client:
        ov = client.get("/api/experiments/overview")
        assert ov.status_code == 200
        assert len(ov.json()["experiments"]) == 3

        # Experiment 1: Phase 2 Reservoir Flow & Level Forecast
        e1 = client.get("/api/experiments/exp1?configuration=C1&split=test&horizon=21")
        assert e1.status_code == 200
        e1b = e1.json()
        assert e1b["summary"]["total_macro_records"] == 672
        assert e1b["summary"]["total_grid_trials"] == 336
        assert e1b["summary"]["completed_ml_dl_cells"] == 64
        assert e1b["summary"]["test_mae_win_counts"]["LightGBM"] == 30
        assert len(e1b["records"]) == 28  # 4 groups x 7 models

        pdf = client.get("/api/experiments/exp1/report.pdf")
        assert pdf.status_code == 200
        assert pdf.headers["content-type"] == "application/pdf"

        # Experiment 2: Weather Forecast Phase 1
        e2 = client.get("/api/experiments/exp2?configuration=1+Standard&horizon=3")
        assert e2.status_code == 200
        e2b = e2.json()
        assert e2b["summary"]["total_records"] == 1200
        assert e2b["summary"]["total_cases"] == 240
        assert e2b["summary"]["dl_beat_both_baselines"] == 213
        assert len(e2b["records"]) == 105  # 21 stations x 5 models

        # Experiment 3: Satellite Reservoir Level Estimation
        e3 = client.get("/api/experiments/exp3?reservoir_id=tarbela")
        assert e3.status_code == 200
        e3b = e3.json()
        assert e3b["summary"]["total_index_months"] == 810
        assert len(e3b["reported_test_models"]) == 6
        assert len(e3b["reservoirs"]) == 6
        assert any(row["observed_level_m"] is not None for row in e3b["satellite_series"])


def test_model_lab_live_testing_and_checkpoint_attachment() -> None:
    with TestClient(app) as client:
        reg = client.get("/api/models/registry")
        assert reg.status_code == 200

        guide = client.get("/api/models/guide")
        assert guide.status_code == 200
        assert len(guide.json()["experiments"]) == 3

        # Live Experiment 1 backtest (2022 flood test origin on Guddu)
        t1 = client.post(
            "/api/models/test/exp1",
            json={"station_id": "guddu", "parameter": "downstream_discharge", "origin_date": "2022-08-25"},
        )
        assert t1.status_code == 200
        t1b = t1.json()
        assert t1b["split_regime"] == "test"
        assert len(t1b["predictions"]) >= 3  # Climatology, Anomaly Persistence, Ridge
        assert len(t1b["timeline"]) > 30
        e1_csv_models = {r["model"] for r in t1b["csv_benchmarks"]["records"]}
        assert {"LightGBM", "XGBoost", "LSTM", "N-BEATS"}.issubset(e1_csv_models)

        # Live Experiment 2 rainfall backtest on Nowshera
        t2 = client.post(
            "/api/models/test/exp2",
            json={"station_id": "nowshera", "origin_date": "2022-08-20"},
        )
        assert t2.status_code == 200
        t2b = t2.json()
        assert len(t2b["predictions"]) >= 2
        e2_csv_models = {r["model"] for r in t2b["csv_benchmarks"]["records"]}
        assert {"Attention", "GRU", "LSTM"}.issubset(e2_csv_models)

        # Live Experiment 3 satellite level estimation on Tarbela
        t3 = client.post(
            "/api/models/test/exp3",
            json={"reservoir_id": "tarbela"},
        )
        assert t3.status_code == 200
        t3b = t3.json()
        assert len(t3b["predictions"]) >= 2
        assert t3b["predictions"][0]["actual_level_m"] is not None
        assert len(t3b["csv_benchmarks"]["reported_test_models"]) == 6

        # Test real checkpoint upload (.npz Ridge weights) -> runs inside live Exp 1 test -> cleanup!
        buf = io.BytesIO()
        np.savez(buf, coef=np.zeros((61, 21), dtype=np.float64))
        buf.seek(0)
        up = client.post(
            "/api/models/upload",
            files={"file": ("unit_ridge_test.npz", buf, "application/octet-stream")},
            data={
                "experiment": "exp1_reservoir",
                "model_name": "Unit Test Attached Ridge",
                "station_id": "guddu",
                "configuration": "C1",
                "parameter": "downstream_discharge",
            },
        )
        assert up.status_code == 200
        model_id = up.json()["id"]

        t1_att = client.post(
            "/api/models/test/exp1",
            json={"station_id": "guddu", "parameter": "downstream_discharge", "origin_date": "2022-08-25"},
        )
        assert t1_att.status_code == 200
        names = [p["model"] for p in t1_att.json()["predictions"]]
        assert "Unit Test Attached Ridge (Attached)" in names

        rm = client.delete(f"/api/models/{model_id}")
        assert rm.status_code == 200
        assert rm.json()["deleted"] is True


def test_live_ffd_normalization_exact_18_pakistan_stations() -> None:
    from backend.live_ffd import FFD_NODE_TO_STATION_ID, live_ffd_service

    sample_nodes = {}
    for name in FFD_NODE_TO_STATION_ID.keys():
        sample_nodes[name] = {
            "status": "normal",
            "label": "Normal flow",
            "discharge": "29,000" if name == "Tarbela Dam" else ("0" if name == "Balloki" else "10,300"),
            "trend": "down" if name == "Tarbela Dam" else "up",
            "level": "1452.120" if name == "Tarbela Dam" else None,
            "stale": False,
            "time": "16-Dec 06 PKT",
        }
    # Add an outside PMD node to ensure it is NOT included
    sample_nodes["Jassar"] = {
        "status": "normal",
        "label": "Normal flow",
        "discharge": "919",
        "trend": "right",
        "level": None,
        "stale": False,
        "time": "16-Dec 06 PKT",
    }
    raw = {
        "updated": "16-Dec-2026 06:00 PKT",
        "updated_iso": "2026-12-16T06:00:00+05:00",
        "stations": 25,
        "national": {"status": "normal", "label": "Normal flow"},
        "headline": {"en": "All major rivers at normal flow"},
        "nodes": sample_nodes,
    }
    from backend.live_weather import live_weather_service
    from backend.basin_network import BASIN_STATIONS

    sample_weather_batch = [
        {
            "current": {
                "time": "2026-12-17T01:15",
                "temperature_2m": 10.0 + i * 0.5,
                "relative_humidity_2m": 60 + (i % 20),
                "precipitation": 0.0,
                "rain": 0.0,
                "weather_code": 0 if i % 2 == 0 else 61,
                "wind_speed_10m": 4.2,
            },
            "daily": {
                "time": ["2026-12-11", "2026-12-12", "2026-12-13", "2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17"],
                "temperature_2m_max": [18.0] * 7,
                "temperature_2m_min": [6.0] * 7,
                "precipitation_sum": [0.0, 0.0, 0.0, 0.0, 0.0, float(i), 1.5 if i == 0 else 0.0],
            },
        }
        for i, _ in enumerate(BASIN_STATIONS)
    ]
    weather_bundle = live_weather_service.normalize_batch(
        sample_weather_batch, fetched_at_iso="2026-12-16T20:15:00Z"
    )
    assert len(weather_bundle["stations"]) == 21

    snap = live_ffd_service.normalize_ffd_payload(
        raw,
        fetched_at_iso="2026-12-16T08:00:00Z",
        cached=False,
        weather_bundle=weather_bundle,
    )
    assert snap["mode"] == "live"
    assert len(snap["stations"]) == 21
    assert snap["summary"]["active_hydro_stations"] == 17  # 18 PK stations minus Balloki ('0' -> No record)
    assert snap["summary"]["active_weather_stations"] == 21
    assert snap["summary"]["basin_avg_temp_c"] is not None
    assert snap["summary"]["wettest_7d_station"] is not None
    assert "reference_readings" not in snap
    assert all(r["station"] != "Jassar" for r in snap["rivers_summary"])
    by_id = {s["id"]: s for s in snap["stations"]}
    assert by_id["tarbela"]["ds_cusecs"] == 29000.0
    assert by_id["tarbela"]["level_ft"] == 1452.12
    assert by_id["tarbela"]["trend_label"] == "Falling"
    assert by_id["tarbela"]["weather"]["t2m_c"] == 10.0
    assert by_id["tarbela"]["weather"]["rain_mm"] == 1.5
    assert by_id["tarbela"]["weather"]["weather_label"] == "Clear sky"
    assert by_id["balloki"]["ds_cusecs"] is None
    assert by_id["balloki"]["flood_status"] == "No Record"
    assert by_id["balloki"]["map_badge_text"] == "No record"
    assert by_id["gobind_sagar_bhakra"]["flood_status"] == "No Record"
    assert by_id["gobind_sagar_bhakra"]["map_badge_text"] == "No record"
    assert by_id["gobind_sagar_bhakra"]["weather"]["t2m_c"] is not None

    # Verify historical timeseries clamps out-of-range live dates cleanly
    with TestClient(app) as client:
        clamped = client.get("/api/historical/station/tarbela", params={"date": "2027-06-01", "window_days": 30})
        assert clamped.status_code == 200
        cb = clamped.json()
        assert cb["records_count"] > 0
        assert cb["effective_center_date"] <= "2025-12-31"
