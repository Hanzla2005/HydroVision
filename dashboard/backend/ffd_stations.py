"""PMD station facts and rolling daily tables, kept separate from the FFC archive."""

from __future__ import annotations

import csv
import logging
import re
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)
FFD_SOURCE_URL = "https://ffd.pmd.gov.pk/"
STATION_PATHS = {
    "tarbela": "dams/tarbela-dam",
    "mangla": "dams/mangla-dam",
    "nowshera": "rivers/kabul/nowshera",
    "kalabagh": "rivers/indus/kala-bagh",
    "chashma": "rivers/indus/chashma",
    "taunsa": "rivers/indus/taunsa",
    "guddu": "rivers/indus/guddu",
    "sukkur": "rivers/indus/sukkur",
    "kotri": "rivers/indus/kotri",
    "rasul": "rivers/jhelum/new-rasul",
    "marala": "rivers/chenab/marala",
    "qadirabad": "rivers/chenab/qadirabad",
    "trimmu": "rivers/chenab/trimmu",
    "panjnad": "rivers/chenab/panjnad",
    "balloki": "rivers/ravi/balloki",
    "sidhnai": "rivers/ravi/sidhnai",
    "sulemanki": "rivers/sutlej/sulemanki",
    "islam": "rivers/sutlej/islam",
}
FLOW_KEYS = ("inflow", "outflow", "discharge")
COLUMNS = {
    "inflow": "Inflow (cusecs)",
    "outflow": "Outflow (cusecs)",
    "discharge": "Discharge (cusecs)",
    "level_ft": "Level (ft)",
    "storage_maf": "Live storage (MAF)",
}
TREND_CODES = {"rising": "up", "falling": "down", "steady": "right"}


def _number(text: str) -> float | None:
    match = re.match(r"^(\d[\d,]*(?:\.\d+)?)(?:\s|$)", text.strip())
    if match:
        return float(match[1].replace(",", ""))
    return None


def _daily_rows(soup: BeautifulSoup) -> list[dict[str, Any]]:
    headings = {label.lower(): key for key, label in COLUMNS.items()}
    headings.update({key: key for key in FLOW_KEYS})
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if not rows:
            continue
        labels = [cell.get_text(" ", strip=True).lower() for cell in rows[0].find_all(["th", "td"])]
        keys = [headings.get(label) for label in labels]
        if "date" not in labels or not set(FLOW_KEYS).intersection(keys):
            continue
        daily = {}
        for row in rows[1:]:
            cells = row.find_all(["th", "td"])
            if len(cells) != len(keys):
                continue
            cell = cells[labels.index("date")]
            stamp = cell.find("time")
            raw_date = (stamp and stamp.get("datetime")) or cell.get_text(strip=True)
            try:
                day = date.fromisoformat(raw_date) if "-" in raw_date else datetime.strptime(raw_date, "%d %b %Y").date()
            except ValueError:
                continue
            values = {key: _number(c.get_text(" ", strip=True)) for key, c in zip(keys, cells) if key}
            daily[day] = {"date": day.isoformat(), **dict.fromkeys(COLUMNS), **values}
        if daily:
            return [daily[day] for day in sorted(daily)]
    return []


def parse_station_page(html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    facts = {}
    for label in soup.find_all("dt"):
        value = label.find_next_sibling("dd")
        if value:
            facts[label.get_text(" ", strip=True).lower()] = value.get_text(" ", strip=True)
    flows = {key: _number(facts.get(key, "")) for key in FLOW_KEYS}
    primary = next((k for k in ("outflow", "discharge", "inflow") if flows[k] is not None), None)
    trend = next((code for word, code in TREND_CODES.items() if word in facts.get(primary, "").lower()), None)
    status = soup.select_one("dd .lh-status")
    classes = status.get("class", []) if status else []
    status_code = next((c.removeprefix("lh-status--") for c in classes if c.startswith("lh-status--")), None)
    stamp = facts.get("reading time", "")
    reading_time = stamp if re.fullmatch(r"\d{1,2}-[A-Za-z]{3} \d{1,2}(:\d{2})? PKT", stamp) else None
    return {
        **flows,
        "primary": primary,
        "level": _number(facts.get("water level", "")),
        "time": reading_time,
        "trend": trend,
        "status": status_code,
        "daily": _daily_rows(soup),
    }


def _fetch_station(station_id: str) -> dict[str, Any]:
    req = urllib.request.Request(FFD_SOURCE_URL + STATION_PATHS[station_id],
                                 headers={"User-Agent": "HydroVision/2.0 (FYP research)"})
    try:
        with urllib.request.urlopen(req, timeout=8) as response:
            page = parse_station_page(response.read().decode("utf-8", "replace"))
        if not page["daily"]:
            logger.warning("No daily table for %s", station_id)
        return page
    except Exception as exc:
        logger.warning("PMD station %s unavailable: %s", station_id, exc)
        return {}


def fetch_station_pages() -> dict[str, dict[str, Any]]:
    # Bound concurrent upstream requests and stay within the API's 60s runtime.
    with ThreadPoolExecutor(max_workers=4) as pool:
        return dict(zip(STATION_PATHS, pool.map(_fetch_station, STATION_PATHS)))


def _write_csv(path: Path, fields: list[str], rows) -> None:
    with NamedTemporaryFile(mode="w", newline="", encoding="utf-8", dir=path.parent,
                            prefix=path.name, delete=False) as tmp:
        writer = csv.DictWriter(tmp, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    Path(tmp.name).replace(path)


def save_records(directory: Path, pages: dict[str, dict[str, Any]]) -> None:
    """Merge revisions by station and day. Preserve missing dates across refreshes."""
    master = directory / "ffd_history.csv"
    records = defaultdict(dict)
    if master.exists():
        with master.open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream):
                day = date.fromisoformat(row["Date"]).isoformat()
                records[row["Station"]][day] = {
                    "date": day, **{key: _number(row.get(label) or "") for key, label in COLUMNS.items()},
                }
    live = []
    for station_id, page in pages.items():
        name = station_id.capitalize()
        daily = page.get("daily", [])
        for point in daily:
            records[name][point["date"]] = point
        page["daily_stale"] = not daily
        history = records.get(name, {})
        page["daily"] = [history[day] for day in sorted(history)[-90:]]
        if page.get("primary"):
            live.append({
                "Station": name, "Reading time": page["time"],
                **{key.title(): page[key] for key in FLOW_KEYS},
                "Table latest date": daily[-1]["date"] if daily else None,
            })
    if live:
        _write_csv(directory / "ffd_live.csv", list(live[0]), live)
    if records:
        rows = (
            {"Station": name, "Date": day, **{label: point[key] for key, label in COLUMNS.items()}}
            for name, history in sorted(records.items())
            for day, point in sorted(history.items())
        )
        _write_csv(master, ["Station", "Date", *COLUMNS.values()], rows)
