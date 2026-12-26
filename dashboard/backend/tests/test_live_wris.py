"""Weekly CWC snapshots stay independent of PMD river discharge and flood tiers."""

import json
from datetime import date, datetime, timedelta

from backend import live_ffd, live_wris


def test_normalize_bulletins_filters_dates_ids_and_missing_values():
    start, end = date(2026, 11, 12), date(2026, 12, 27)
    base = {"reservoir_id": "D00993", "date": "2026-12-24", "storage_pct": 46.73}
    rows = [
        {**base, "level_m": 492.514, "storage_bcm": 2.911},
        {**base, "date": start, "level_m": float("nan"), "storage_pct": 0.0},
        {**base, "date": "2026-11-11"},
        {**base, "date": "2026-12-28"},
        {**base, "date": "NaT"},
        {**base, "reservoir_id": "other"},
        {**base, "reservoir_id": "D00579", "storage_pct": float("inf")},
    ]
    result = live_wris._normalize(rows, start, end)
    assert list(result) == ["gobind_sagar_bhakra"]
    first, last = result["gobind_sagar_bhakra"]
    assert first["storage_pct"] == 0 and first["level_m"] is None
    assert last["date"] == "2026-12-24" and last["level_m"] == 492.514
    json.dumps(result, allow_nan=False)


def test_three_reservoirs_and_partial_refresh(monkeypatch, tmp_path):
    service = live_ffd.LiveFFDService(storage_dir=tmp_path)
    monkeypatch.setattr(live_ffd.live_weather_service, "get_live_basin_weather", lambda **kw: None)
    monkeypatch.setattr(live_ffd, "fetch_station_pages", lambda: {})
    monkeypatch.setattr(service, "_fetch_raw_json", lambda: {
        "nodes": {"Tarbela Dam": {"discharge": "100", "status": "normal"}}
    })
    today = datetime.now(live_wris.IST).date()

    def fetch(start, end):
        assert end == today and (end - start).days == 45
        return [
            {"reservoir_id": rid, "date": today, "level_m": 410 + i,
             "storage_pct": 42.12 + i, "storage_bcm": 2 + i}
            for i, rid in enumerate(["D00993", "D00579", "D03535"])
        ]

    monkeypatch.setattr(live_wris, "_fetch_rows", fetch)
    snap = service.get_live_pakistan_snapshot()
    by_id = {s["id"]: s for s in snap["stations"]}
    for i, key in enumerate(["gobind_sagar_bhakra", "pong", "thein_ranjit_sagar"]):
        station = by_id[key]
        assert station["obs_time"] == str(today)
        assert station["fill_pct"] == 42.12 + i and station["storage_bcm"] == 2 + i
        assert station["level_m"] == 410 + i
        assert station["peak_cusecs"] is None and not station["stale"]
    assert snap["summary"]["active_hydro_stations"] == 4
    assert snap["summary"]["active_pakistan_stations"] == 1
    assert snap["summary"]["active_indian_reservoirs"] == 3
    assert snap["summary"]["stations_in_flood"] == 0
    assert snap["summary"]["peak_discharge"]["id"] == "tarbela"
    monkeypatch.setattr(live_wris, "_fetch_rows", lambda start, end: fetch(start, end)[:1])
    partial = live_wris.get_india_readings(snap)
    assert not partial["gobind_sagar_bhakra"]["stale"]
    assert partial["pong"]["bulletin_fallback"] and partial["thein_ranjit_sagar"]["stale"]


def test_cwc_failure_and_expired_cache(monkeypatch):
    def fail(*args):
        raise TimeoutError()

    monkeypatch.setattr(live_wris, "_fetch_rows", fail)
    expired = datetime.now(live_wris.IST).date() - timedelta(days=46)
    assert live_wris.get_india_readings({"stations": [{"id": "pong", "weekly": [{"date": str(expired)}]}]}) == {}
