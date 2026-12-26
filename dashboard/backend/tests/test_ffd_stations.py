"""Offline regression coverage for the public station pages and rolling archive."""

import csv
from io import StringIO

from fastapi.testclient import TestClient

from backend import live_ffd
from backend.ffd_stations import STATION_PATHS, parse_station_page, save_records
from backend.main import app
from backend.routers import live

PAGE = """
<dl>
  <dt>Status</dt><dd><span class="lh-status lh-status--normal">Normal flow</span></dd>
  <dt>Inflow</dt><dd>20,000 <small>cusecs · falling</small></dd>
  <dt>Outflow</dt><dd>0 <small>cusecs · steady</small></dd>
  <dt>Season peak</dt><dd>85,000 cusecs</dd>
  <dt>Water level</dt><dd>1,453.06 ft</dd>
  <dt>Reading time</dt><dd>26-Dec 06 PKT</dd>
</dl>
<table><tr><th>Category</th><th>From (cusecs)</th></tr></table>
<table>
  <tr><th>Date</th><th>Level (ft)</th><th>Inflow (cusecs)</th><th>Outflow (cusecs)</th><th>Live storage (MAF)</th></tr>
  <tr><th><time datetime="2026-12-26">26 Dec 2026</time></th><td>1,453.06</td><td>20,200</td><td>8,000</td><td>1.110</td></tr>
  <tr><th>24 Dec 2026</th><td>—</td><td>—</td><td>0</td><td>—</td></tr>
  <tr><th>Invalid date</th><td>—</td><td>—</td><td>0</td><td>—</td></tr>
</table>
"""


def test_station_facts_and_daily_rows_are_independent():
    page = parse_station_page(PAGE)
    assert page["primary"] == "outflow"
    assert page["outflow"] == 0 and page["inflow"] == 20000
    assert page["time"] == "26-Dec 06 PKT" and page["trend"] == "right"
    assert page["level"] == 1453.06 and page["status"] == "normal"
    first, last = page["daily"]
    assert first["date"] == "2026-12-24" and first["inflow"] is None and first["outflow"] == 0
    assert last["date"] == "2026-12-26" and last["outflow"] == 8000
    assert last["inflow"] == 20200 and last["storage_maf"] == 1.11


def test_daily_discharge_and_inflow_only():
    page = parse_station_page("""
      <dl><dt>Inflow</dt><dd>15,370 cusecs · falling</dd></dl>
      <table><tr><th>Date</th><th>Discharge (cusecs)</th></tr>
      <tr><td>2026-12-26</td><td>15,576</td></tr></table>""")
    assert page["daily"][0]["discharge"] == 15576
    assert page["primary"] == "inflow" and page["trend"] == "down"
    snap = live_ffd.LiveFFDService().normalize_ffd_payload(
        {}, pages={"sukkur": page}, fetched_at_iso="2026-12-26T12:00:00Z", cached=False
    )
    station = next(s for s in snap["stations"] if s["id"] == "sukkur")
    assert station["us_cusecs"] == 15370 and station["ds_cusecs"] is None
    assert station["peak_cusecs"] == 15370


def test_revisions_missing_days_and_failed_page(tmp_path):
    save_records(tmp_path, {"tarbela": parse_station_page(PAGE), "mangla": parse_station_page(PAGE)})
    revised = parse_station_page(PAGE.replace("8,000", "9,000"))
    revised["daily"] = revised["daily"][-1:]
    pages = {"tarbela": revised, "mangla": {}}
    save_records(tmp_path, pages)
    assert pages["mangla"]["daily_stale"]
    assert pages["mangla"]["daily"][-1]["outflow"] == 8000
    assert [row["outflow"] for row in pages["tarbela"]["daily"]] == [0, 9000]
    with (tmp_path / "ffd_history.csv").open() as stream:
        assert len(list(csv.DictReader(stream))) == 4


def test_api_station_coverage_cache_and_csv(tmp_path, monkeypatch):
    service = live_ffd.LiveFFDService(storage_dir=tmp_path)
    assert set(STATION_PATHS) == set(live_ffd.FFD_NODE_TO_STATION_ID.values())
    calls = []

    def station_pages():
        calls.append(1)
        return {key: parse_station_page(PAGE) for key in STATION_PATHS}

    monkeypatch.setattr(live, "live_ffd_service", service)
    monkeypatch.setattr(live_ffd, "fetch_station_pages", station_pages)
    monkeypatch.setattr(live_ffd, "get_india_readings", lambda previous: {})
    monkeypatch.setattr(live_ffd.live_weather_service, "get_live_basin_weather", lambda **kw: None)
    monkeypatch.setattr(service, "_fetch_raw_json", lambda: {
        "nodes": {"Tarbela Dam": {"discharge": "1,000", "time": "26-Dec 06 PKT", "status": "normal"}},
        "updated_iso": "2026-12-26T06:00:00+05:00",
    })
    with TestClient(app) as client:
        url = "/api/live/pakistan"
        quick = client.get(url, params={"quick": True}).json()
        assert not quick["station_pages_loaded"] and not calls
        snap = client.get(url).json()
        assert snap["summary"]["active_hydro_stations"] == 18
        assert len([s for s in snap["stations"] if s.get("daily")]) == 18
        assert all("daily" not in s for s in snap["stations"] if s["country"] == "India")
        tarbela = next(s for s in snap["stations"] if s["id"] == "tarbela")
        assert tarbela["ds_cusecs"] == 0 and tarbela["us_cusecs"] == 20000
        assert tarbela["trend_label"] == "Steady"
        assert client.get(url).json()["cached"]
        for dataset, count in (("live", 18), ("history", 36)):
            response = client.get(url + "/export", params={"dataset": dataset})
            assert response.status_code == 200
            assert len(list(csv.DictReader(StringIO(response.text)))) == count
        assert len(calls) == 1
        monkeypatch.setattr(service, "_fetch_raw_json", lambda: {})
        assert client.get(url, params={"refresh": True}).json()["summary"]["active_hydro_stations"] == 18
        assert len(calls) == 2
        monkeypatch.setattr(live_ffd, "fetch_station_pages", lambda: {})
        assert client.get(url, params={"refresh": True}).json()["stale_cache_warning"]


def test_newer_summary_does_not_mix_observation_times():
    raw = {"updated_iso": "2027-01-01T06:00:00+05:00", "nodes": {
        "Tarbela Dam": {"time": "01-Jan 06 PKT", "discharge": "2,345", "status": "normal"}
    }}
    snap = live_ffd.LiveFFDService().normalize_ffd_payload(
        raw, pages={"tarbela": parse_station_page(PAGE)}, cached=False, fetched_at_iso=raw["updated_iso"]
    )
    station = next(s for s in snap["stations"] if s["id"] == "tarbela")
    assert station["us_cusecs"] is None and station["ds_cusecs"] == 2345
    assert station["trend_label"] is None and len(station["daily"]) == 2
