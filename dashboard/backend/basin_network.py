"""Indus Basin 21-Point Hydrological & Meteorological Monitoring Network.

Matches the official revised HydroVision datasets:
  - Pakistan FFC (18 points, 1982–2025 daily via Pakistan_FFC_18_Points.xlsx):
      * 3 storage reservoirs: Tarbela, Chashma, Mangla
      * 15 river flow monitoring points: Nowshera (Kabul, D/S only), Kalabagh, Taunsa,
        Guddu, Sukkur, Kotri, Rasul, Marala, Qadirabad, Trimmu, Panjnad, Balloki,
        Sidhnai, Sulemanki, Islam.
  - India CWC (3 reservoirs, 2001–2022 daily): Gobind Sagar-Bhakra, Pong, Thein-Ranjit Sagar.
  - Daily weather observations (T2M, RH2M, Rain) across all 21 locations.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class FloodThresholds:
    """Official PMD / FFC barrage flood limits in Cusecs."""
    low: float
    medium: float
    high: float
    very_high: float
    exceptionally_high: float


@dataclass(frozen=True)
class BasinStation:
    num: int
    id: str
    name: str
    lat: float
    lon: float
    country: str             # "Pakistan" | "India"
    category: str            # "storage" | "pass_through"
    river: str               # "Indus" | "Kabul" | "Jhelum" | "Chenab" | "Ravi" | "Beas" | "Sutlej"
    source_agency: str       # "FFC (Pakistan)" | "CWC (India)"
    data_period: str         # "1982–2025" | "2001–2022"
    short_role: str
    plain_explanation: str
    next_ids: tuple[str, ...]
    max_level_ft: float | None = None
    max_level_m: float | None = None
    thresholds: FloodThresholds | None = None
    has_upstream: bool = True
    has_downstream: bool = True
    water_level_status: str | None = None
    storage_bcm_status: str | None = None


# Official PMD / Flood Forecasting Division (FFD) discharge severity scale
# Plus dedicated non-flood status for India CWC level-only reservoirs (no cusecs discharge data).
FLOOD_STATUS_META: dict[str, dict[str, str]] = {
    "Normal": {"label": "Normal Flow", "color": "#16a34a", "short": "Normal"},
    "Low Flood": {"label": "Low Flood", "color": "#2563eb", "short": "Low"},
    "Medium Flood": {"label": "Medium Flood", "color": "#eab308", "short": "Medium"},
    "High Flood": {"label": "High Flood", "color": "#f97316", "short": "High"},
    "Very High Flood": {"label": "Very High Flood", "color": "#ef4444", "short": "Very High"},
    "Exceptionally High": {"label": "Exceptionally High", "color": "#991b1b", "short": "Extreme"},
    "Level Only (CWC)": {"label": "CWC Level Only (m)", "color": "#7c3aed", "short": "Level"},
    "No Data": {"label": "No Record on Date", "color": "#64748b", "short": "No Data"},
}

FLOOD_STATUS_RANK: dict[str, int] = {
    "No Data": -2,
    "Level Only (CWC)": -1,
    "Normal": 0,
    "Low Flood": 1,
    "Medium Flood": 2,
    "High Flood": 3,
    "Very High Flood": 4,
    "Exceptionally High": 5,
}


def classify_station_flood_status(
    station: BasinStation,
    us_cusecs: float | None,
    ds_cusecs: float | None,
    level_m: float | None,
    max_level_m: float | None,
) -> tuple[str, str]:
    """Return (status_key, hex_color) using official PMD/FFD/NDMA cusecs flood limits.

    Stations without discharge observations (India CWC reservoirs reporting water level in metres
    only) are explicitly classified as 'Level Only (CWC)' rather than fabricating a PMD flood tier.
    """
    vals = [v for v in (us_cusecs, ds_cusecs) if v is not None]
    peak_q = max(vals) if vals else None

    if peak_q is not None and station.thresholds is not None:
        th = station.thresholds
        if peak_q >= th.exceptionally_high:
            key = "Exceptionally High"
        elif peak_q >= th.very_high:
            key = "Very High Flood"
        elif peak_q >= th.high:
            key = "High Flood"
        elif peak_q >= th.medium:
            key = "Medium Flood"
        elif peak_q >= th.low:
            key = "Low Flood"
        else:
            key = "Normal"
        return key, FLOOD_STATUS_META[key]["color"]

    if level_m is not None:
        return "Level Only (CWC)", FLOOD_STATUS_META["Level Only (CWC)"]["color"]

    return "No Data", FLOOD_STATUS_META["No Data"]["color"]


# Exact 21 official HydroVision monitoring locations (18 Pakistan FFC + 3 India CWC)
BASIN_STATIONS: list[BasinStation] = [
    # --- PAKISTAN FFC: INDUS & KABUL (8) ---
    BasinStation(
        num=1,
        id="tarbela",
        name="Tarbela",
        lat=34.08970,
        lon=72.69698,
        country="Pakistan",
        category="storage",
        river="Indus",
        source_agency="FFC (Pakistan)",
        data_period="1982–2025",
        short_role="Storage Reservoir (Pakistan)",
        plain_explanation=(
            "Pakistan's largest reservoir on the Indus River (Max conservation level: 1,550 ft). "
            "Releases meet the Kabul River (Nowshera) at Attock before entering Kalabagh."
        ),
        next_ids=("kalabagh",),
        max_level_ft=1550.0,
        max_level_m=472.44,
        thresholds=FloodThresholds(250_000, 375_000, 500_000, 650_000, 800_000),
        water_level_status="Available",
        storage_bcm_status="Missing",
    ),
    BasinStation(
        num=2,
        id="nowshera",
        name="Nowshera",
        lat=34.00691,
        lon=71.97766,
        country="Pakistan",
        category="pass_through",
        river="Kabul",
        source_agency="FFC (Pakistan)",
        data_period="1982–2025",
        short_role="River Gauge (Kabul · D/S Only)",
        plain_explanation=(
            "Nowshera Bridge gauge on the Kabul River (downstream discharge series only). "
            "Flows east into the Indus River at Attock upstream of Kalabagh."
        ),
        next_ids=("kalabagh",),
        thresholds=FloodThresholds(60_000, 90_000, 140_000, 200_000, 250_000),
        has_upstream=False,
        has_downstream=True,
    ),
    BasinStation(
        num=3,
        id="kalabagh",
        name="Kalabagh",
        lat=32.92017,
        lon=71.51907,
        country="Pakistan",
        category="pass_through",
        river="Indus",
        source_agency="FFC (Pakistan)",
        data_period="1982–2025",
        short_role="River Flow Barrage (Indus + Kabul)",
        plain_explanation=(
            "Jinnah Barrage at Kalabagh receives combined Indus releases from Tarbela and Kabul "
            "River inflows from Nowshera, routing flow south to Chashma."
        ),
        next_ids=("chashma",),
        thresholds=FloodThresholds(250_000, 375_000, 500_000, 650_000, 800_000),
    ),
    BasinStation(
        num=4,
        id="chashma",
        name="Chashma",
        lat=32.43677,
        lon=71.38021,
        country="Pakistan",
        category="storage",
        river="Indus",
        source_agency="FFC (Pakistan)",
        data_period="1982–2025",
        short_role="Storage Reservoir (Pakistan)",
        plain_explanation=(
            "Mid-Indus storage reservoir & barrage (Max conservation level: 649 ft). "
            "Regulates Indus River inflows from Kalabagh before sending water south to Taunsa."
        ),
        next_ids=("taunsa",),
        max_level_ft=649.0,
        max_level_m=197.82,
        thresholds=FloodThresholds(250_000, 375_000, 500_000, 650_000, 800_000),
        water_level_status="Available",
        storage_bcm_status="Missing",
    ),
    BasinStation(
        num=5,
        id="taunsa",
        name="Taunsa",
        lat=30.51295,
        lon=70.84837,
        country="Pakistan",
        category="pass_through",
        river="Indus",
        source_agency="FFC (Pakistan)",
        data_period="1982–2025",
        short_role="River Flow Barrage (Indus)",
        plain_explanation=(
            "Indus River flow from Chashma passes through Taunsa Barrage and continues south "
            "to merge with the five eastern Punjab rivers (Panjnad) at Mithankot above Guddu."
        ),
        next_ids=("guddu",),
        thresholds=FloodThresholds(250_000, 375_000, 500_000, 650_000, 800_000),
    ),
    BasinStation(
        num=6,
        id="guddu",
        name="Guddu",
        lat=28.41889,
        lon=69.71328,
        country="Pakistan",
        category="pass_through",
        river="Indus",
        source_agency="FFC (Pakistan)",
        data_period="1982–2025",
        short_role="River Flow Barrage (All Rivers Combined)",
        plain_explanation=(
            "Northern Sindh barrage carrying the combined flow of Indus (Taunsa) and all five "
            "eastern Punjab rivers (Panjnad) southward to Sukkur."
        ),
        next_ids=("sukkur",),
        thresholds=FloodThresholds(200_000, 350_000, 500_000, 700_000, 900_000),
    ),
    BasinStation(
        num=7,
        id="sukkur",
        name="Sukkur",
        lat=27.68022,
        lon=68.84562,
        country="Pakistan",
        category="pass_through",
        river="Indus",
        source_agency="FFC (Pakistan)",
        data_period="1982–2025",
        short_role="River Flow Barrage (Indus)",
        plain_explanation=(
            "Central Sindh barrage routing combined Indus Basin discharge from Guddu toward Kotri."
        ),
        next_ids=("kotri",),
        thresholds=FloodThresholds(200_000, 350_000, 500_000, 700_000, 900_000),
    ),
    BasinStation(
        num=8,
        id="kotri",
        name="Kotri",
        lat=25.44246,
        lon=68.31661,
        country="Pakistan",
        category="pass_through",
        river="Indus",
        source_agency="FFC (Pakistan)",
        data_period="1982–2025",
        short_role="Final Downstream Barrage (Indus)",
        plain_explanation=(
            "Final barrage on the Indus River near Hyderabad. Every upstream river in the "
            "21-station network passes Kotri before reaching the Arabian Sea."
        ),
        next_ids=(),
        thresholds=FloodThresholds(200_000, 300_000, 450_000, 650_000, 800_000),
    ),

    # --- PAKISTAN FFC: JHELUM (2) ---
    BasinStation(
        num=9,
        id="mangla",
        name="Mangla",
        lat=33.14179,
        lon=73.64290,
        country="Pakistan",
        category="storage",
        river="Jhelum",
        source_agency="FFC (Pakistan)",
        data_period="1982–2025",
        short_role="Storage Reservoir (Pakistan)",
        plain_explanation=(
            "Jhelum River storage reservoir in Pakistan (Max conservation level: 1,242 ft). "
            "Releases pass Rasul and join the Chenab River at Trimmu."
        ),
        next_ids=("rasul",),
        max_level_ft=1242.0,
        max_level_m=378.56,
        thresholds=FloodThresholds(75_000, 110_000, 150_000, 225_000, 300_000),
        water_level_status="Available",
        storage_bcm_status="Missing",
    ),
    BasinStation(
        num=10,
        id="rasul",
        name="Rasul",
        lat=32.68291,
        lon=73.51828,
        country="Pakistan",
        category="pass_through",
        river="Jhelum",
        source_agency="FFC (Pakistan)",
        data_period="1982–2025",
        short_role="River Flow Barrage (Jhelum)",
        plain_explanation=(
            "Jhelum releases from Mangla pass Rasul Barrage and flow southwest to join the Chenab at Trimmu."
        ),
        next_ids=("trimmu",),
        thresholds=FloodThresholds(75_000, 110_000, 150_000, 225_000, 300_000),
    ),

    # --- PAKISTAN FFC: CHENAB (4) ---
    BasinStation(
        num=11,
        id="marala",
        name="Marala",
        lat=32.67244,
        lon=74.46438,
        country="Pakistan",
        category="pass_through",
        river="Chenab",
        source_agency="FFC (Pakistan)",
        data_period="1982–2025",
        short_role="River Flow Headworks (Chenab Entry)",
        plain_explanation=(
            "Entry headworks on the Chenab River below Akhnoor. Flow passes Khanki Barrage "
            "before reaching Qadirabad, Trimmu, and Panjnad."
        ),
        next_ids=("qadirabad",),
        thresholds=FloodThresholds(100_000, 150_000, 200_000, 400_000, 600_000),
    ),
    BasinStation(
        num=12,
        id="qadirabad",
        name="Qadirabad",
        lat=32.31987,
        lon=73.68616,
        country="Pakistan",
        category="pass_through",
        river="Chenab",
        source_agency="FFC (Pakistan)",
        data_period="1982–2025",
        short_role="River Flow Barrage (Chenab)",
        plain_explanation=(
            "Chenab water from Marala (via Khanki Barrage) passes Qadirabad and merges with the Jhelum at Trimmu."
        ),
        next_ids=("trimmu",),
        thresholds=FloodThresholds(100_000, 150_000, 200_000, 400_000, 600_000),
    ),
    BasinStation(
        num=13,
        id="trimmu",
        name="Trimmu",
        lat=31.14500,
        lon=72.13000,
        country="Pakistan",
        category="pass_through",
        river="Chenab",
        source_agency="FFC (Pakistan)",
        data_period="1982–2025",
        short_role="Confluence Headworks (Jhelum + Chenab)",
        plain_explanation=(
            "Confluence where Jhelum (Rasul) and Chenab (Qadirabad) combine and continue south to Panjnad."
        ),
        next_ids=("panjnad",),
        thresholds=FloodThresholds(150_000, 200_000, 300_000, 450_000, 600_000),
    ),
    BasinStation(
        num=14,
        id="panjnad",
        name="Panjnad",
        lat=29.34662,
        lon=71.02019,
        country="Pakistan",
        category="pass_through",
        river="Chenab",
        source_agency="FFC (Pakistan)",
        data_period="1982–2025",
        short_role="Confluence Headworks (5 Eastern Rivers)",
        plain_explanation=(
            "Confluence headworks where Sutlej/Beas (Islam) meets combined Jhelum, Chenab (Trimmu), "
            "and Ravi (Sidhnai, synced at Ahmadpur Sial) before joining the Indus at Mithankot above Guddu."
        ),
        next_ids=("guddu",),
        thresholds=FloodThresholds(150_000, 250_000, 400_000, 550_000, 700_000),
    ),

    # --- PAKISTAN FFC: RAVI (2) ---
    BasinStation(
        num=15,
        id="balloki",
        name="Balloki",
        lat=31.18996,
        lon=73.88617,
        country="Pakistan",
        category="pass_through",
        river="Ravi",
        source_agency="FFC (Pakistan)",
        data_period="1982–2025",
        short_role="River Flow Headworks (Ravi)",
        plain_explanation=(
            "Ravi River headworks receiving upstream flow from Thein-Ranjit Sagar (via Madhopur, Jassar, and Shahdara) "
            "and routing downstream to Sidhnai."
        ),
        next_ids=("sidhnai",),
        thresholds=FloodThresholds(40_000, 65_000, 90_000, 135_000, 180_000),
    ),
    BasinStation(
        num=16,
        id="sidhnai",
        name="Sidhnai",
        lat=30.57219,
        lon=72.15742,
        country="Pakistan",
        category="pass_through",
        river="Ravi",
        source_agency="FFC (Pakistan)",
        data_period="1982–2025",
        short_role="River Flow Headworks (Ravi)",
        plain_explanation=(
            "Ravi water from Balloki passes Sidhnai and joins the Chenab near Ahmadpur Sial above Panjnad."
        ),
        next_ids=("panjnad",),
        thresholds=FloodThresholds(30_000, 46_000, 60_000, 90_000, 130_000),
    ),

    # --- PAKISTAN FFC: SUTLEJ (2) ---
    BasinStation(
        num=17,
        id="sulemanki",
        name="Sulemanki",
        lat=30.37811,
        lon=73.86636,
        country="Pakistan",
        category="pass_through",
        river="Sutlej",
        source_agency="FFC (Pakistan)",
        data_period="1982–2025",
        short_role="River Flow Headworks (Sutlej + Beas)",
        plain_explanation=(
            "Sutlej entry headworks receiving combined releases from Gobind Sagar-Bhakra (Sutlej) and Pong (Beas) "
            "merged at Harike Barrage and passing Hussainiwala / Ganda Singh Wala."
        ),
        next_ids=("islam",),
        thresholds=FloodThresholds(50_000, 80_000, 120_000, 175_000, 225_000),
    ),
    BasinStation(
        num=18,
        id="islam",
        name="Islam",
        lat=29.82704,
        lon=72.54905,
        country="Pakistan",
        category="pass_through",
        river="Sutlej",
        source_agency="FFC (Pakistan)",
        data_period="1982–2025",
        short_role="River Flow Headworks (Sutlej)",
        plain_explanation=(
            "Sutlej flow from Sulemanki passes Islam Headworks and joins the combined eastern rivers at Panjnad."
        ),
        next_ids=("panjnad",),
        thresholds=FloodThresholds(50_000, 80_000, 120_000, 175_000, 225_000),
    ),

    # --- INDIA CWC: 3 UPSTREAM STORAGE RESERVOIRS (2001–2022) ---
    BasinStation(
        num=19,
        id="gobind_sagar_bhakra",
        name="Gobind Sagar-Bhakra",
        lat=31.38855077,
        lon=76.53720479,
        country="India",
        category="storage",
        river="Sutlej",
        source_agency="CWC (India)",
        data_period="2001–2022",
        short_role="Storage Reservoir (India)",
        plain_explanation=(
            "Sutlej storage dam in India (Full Reservoir Level: 512.06 m). "
            "Releases meet the Beas (Pong) at Harike before entering Pakistan at Sulemanki."
        ),
        next_ids=("sulemanki",),
        max_level_ft=1680.0,
        max_level_m=512.06,
        has_upstream=False,
        has_downstream=False,
        water_level_status="Available",
        storage_bcm_status="Available",
    ),
    BasinStation(
        num=20,
        id="pong",
        name="Pong",
        lat=31.99344125,
        lon=76.05174080,
        country="India",
        category="storage",
        river="Beas",
        source_agency="CWC (India)",
        data_period="2001–2022",
        short_role="Storage Reservoir (India)",
        plain_explanation=(
            "Beas storage dam in India (Full Reservoir Level: 423.67 m). "
            "Releases merge into the Sutlej at Harike upstream of Sulemanki."
        ),
        next_ids=("sulemanki",),
        max_level_ft=1390.0,
        max_level_m=423.67,
        has_upstream=False,
        has_downstream=False,
        water_level_status="Available",
        storage_bcm_status="Available",
    ),
    BasinStation(
        num=21,
        id="thein_ranjit_sagar",
        name="Thein-Ranjit Sagar",
        lat=32.48447018,
        lon=75.76540312,
        country="India",
        category="storage",
        river="Ravi",
        source_agency="CWC (India)",
        data_period="2001–2022",
        short_role="Storage Reservoir (India)",
        plain_explanation=(
            "Upstream Ravi storage dam in India (Full Reservoir Level: 527.91 m; omitted in Pakistan-only PMD charts). "
            "Releases pass Madhopur, Jassar, and Shahdara before reaching Balloki and Sidhnai."
        ),
        next_ids=("balloki",),
        max_level_ft=1732.0,
        max_level_m=527.91,
        has_upstream=False,
        has_downstream=False,
        water_level_status="Available",
        storage_bcm_status="Available",
    ),
]

STATION_BY_ID: dict[str, BasinStation] = {s.id: s for s in BASIN_STATIONS}

RIVER_COLORS: dict[str, str] = {
    "Indus": "#0ea5e9",    # Sky Blue
    "Kabul": "#06b6d4",    # Cyan
    "Jhelum": "#a855f7",   # Purple
    "Chenab": "#14b8a6",   # Teal
    "Ravi": "#f59e0b",     # Amber
    "Beas": "#fb7185",     # Pink-Coral
    "Sutlej": "#f43f5e",   # Rose Red
    "Panjnad": "#0d9488",  # Deep Teal (5 combined eastern rivers)
}

# Exact 20 hydrologically verified river segments matching PMD Flood Forecasting Division
# + official India CWC/BBMB headwaters + HydroVision C3 graph edges:
# - Attock Confluence (33.8900, 72.2400): Kabul (Nowshera) joins Indus (Tarbela) above Kalabagh
# - Khanki Barrage (32.4031, 73.9720): official PMD barrage along Marala -> Qadirabad (Chenab)
# - Madhopur (32.3614, 75.5943) -> Jassar (32.1000, 74.9500) -> Shahdara (31.6211, 74.2824) along Ravi
# - Harike Barrage (31.1663, 74.9418): Beas (Pong) merges into Sutlej (Bhakra) -> Ganda Singh Wala -> Sulemanki
# - Trimmu (31.1450, 72.1300): Jhelum (Rasul) merges into Chenab (Qadirabad)
# - Ahmadpur Sial Sync (30.5750, 71.8350): Ravi (Sidhnai) merges into Chenab (Trimmu) above Panjnad
# - Panjnad (29.3466, 71.0202): Sutlej (Islam) merges with combined Jhelum-Chenab-Ravi (Uch Sharif)
# - Mithankot Sync (28.9595, 70.3651): Panjnad River merges into Indus (Taunsa) above Guddu
FLOW_SEGMENTS: list[dict[str, Any]] = [
    # Indus Main Stem & Kabul Tributary
    {
        "id": "tarbela__kalabagh",
        "from_id": "tarbela",
        "to_id": "kalabagh",
        "river": "Indus",
        "waypoints": [
            [72.69698, 34.08970],
            [72.52, 33.97],
            [72.34, 33.91],
            [72.24, 33.89],  # Attock Confluence (Indus + Kabul)
            [72.16, 33.74],
            [72.02, 33.56],
            [71.89, 33.37],
            [71.75, 33.17],
            [71.63, 33.01],
            [71.51907, 32.92017],
        ],
    },
    {
        "id": "nowshera__kalabagh",
        "from_id": "nowshera",
        "to_id": "kalabagh",
        "river": "Kabul",
        "waypoints": [
            [71.97766, 34.00691],
            [72.08, 33.97],
            [72.18, 33.93],
            [72.24, 33.89],  # Attock Confluence (Kabul joins Indus)
            [72.16, 33.74],
            [72.02, 33.56],
            [71.89, 33.37],
            [71.75, 33.17],
            [71.63, 33.01],
            [71.51907, 32.92017],
        ],
    },
    {
        "id": "kalabagh__chashma",
        "from_id": "kalabagh",
        "to_id": "chashma",
        "river": "Indus",
        "waypoints": [
            [71.51907, 32.92017],
            [71.48, 32.80],
            [71.43, 32.66],
            [71.40, 32.55],
            [71.38021, 32.43677],
        ],
    },
    {
        "id": "chashma__taunsa",
        "from_id": "chashma",
        "to_id": "taunsa",
        "river": "Indus",
        "waypoints": [
            [71.38021, 32.43677],
            [71.33, 32.22],
            [71.24, 31.98],
            [71.13, 31.76],
            [71.02, 31.52],
            [70.95, 31.26],
            [70.91, 31.01],
            [70.88, 30.76],
            [70.84837, 30.51295],
        ],
    },
    {
        "id": "taunsa__guddu",
        "from_id": "taunsa",
        "to_id": "guddu",
        "river": "Indus",
        "waypoints": [
            [70.84837, 30.51295],
            [70.82, 30.26],
            [70.79, 29.98],
            [70.73, 29.72],
            [70.64, 29.45],
            [70.51, 29.18],
            [70.3651, 28.9595],  # Mithankot Sync/Confluence (Indus + Panjnad)
            [70.20, 28.80],
            [70.03, 28.66],
            [69.87, 28.53],
            [69.71328, 28.41889],
        ],
    },
    {
        "id": "guddu__sukkur",
        "from_id": "guddu",
        "to_id": "sukkur",
        "river": "Indus",
        "waypoints": [
            [69.71328, 28.41889],
            [69.54, 28.31],
            [69.37, 28.18],
            [69.19, 28.04],
            [69.02, 27.88],
            [68.92, 27.76],
            [68.84562, 27.68022],
        ],
    },
    {
        "id": "sukkur__kotri",
        "from_id": "sukkur",
        "to_id": "kotri",
        "river": "Indus",
        "waypoints": [
            [68.84562, 27.68022],
            [68.68, 27.52],
            [68.48, 27.32],
            [68.28, 27.10],
            [68.12, 26.86],
            [67.98, 26.60],
            [67.93, 26.32],
            [68.02, 26.05],
            [68.16, 25.80],
            [68.26, 25.60],
            [68.31661, 25.44246],
        ],
    },

    # Jhelum Branch
    {
        "id": "mangla__rasul",
        "from_id": "mangla",
        "to_id": "rasul",
        "river": "Jhelum",
        "waypoints": [
            [73.64290, 33.14179],
            [73.71, 33.03],
            [73.72, 32.92],
            [73.65, 32.81],
            [73.51828, 32.68291],
        ],
    },
    {
        "id": "rasul__trimmu",
        "from_id": "rasul",
        "to_id": "trimmu",
        "river": "Jhelum",
        "waypoints": [
            [73.51828, 32.68291],
            [73.28, 32.59],
            [72.98, 32.48],
            [72.68, 32.35],
            [72.44, 32.18],
            [72.28, 31.94],
            [72.22, 31.66],
            [72.18, 31.40],
            [72.13000, 31.14500],
        ],
    },

    # Chenab Branch
    {
        "id": "marala__qadirabad",
        "from_id": "marala",
        "to_id": "qadirabad",
        "river": "Chenab",
        "waypoints": [
            [74.46438, 32.67244],
            [74.26, 32.55],
            [74.11, 32.47],
            [73.9720, 32.4031],  # Khanki Barrage (official PMD intermediate barrage)
            [73.83, 32.36],
            [73.68616, 32.31987],
        ],
    },
    {
        "id": "qadirabad__trimmu",
        "from_id": "qadirabad",
        "to_id": "trimmu",
        "river": "Chenab",
        "waypoints": [
            [73.68616, 32.31987],
            [73.45, 32.16],
            [73.20, 31.98],
            [72.95, 31.78],
            [72.71, 31.59],
            [72.46, 31.40],
            [72.27, 31.26],
            [72.13000, 31.14500],
        ],
    },
    {
        "id": "trimmu__panjnad",
        "from_id": "trimmu",
        "to_id": "panjnad",
        "river": "Chenab",
        "waypoints": [
            [72.13000, 31.14500],
            [72.01, 30.94],
            [71.90, 30.75],
            [71.835, 30.575],  # Ahmadpur Sial Confluence (Ravi joins Chenab)
            [71.68, 30.36],
            [71.50, 30.16],
            [71.36, 29.94],
            [71.24, 29.70],
            [71.13, 29.50],
            [71.02019, 29.34662],
        ],
    },
    {
        "id": "panjnad__guddu",
        "from_id": "panjnad",
        "to_id": "guddu",
        "river": "Panjnad",
        "waypoints": [
            [71.02019, 29.34662],
            [70.82, 29.21],
            [70.58, 29.08],
            [70.3651, 28.9595],  # Mithankot Sync/Confluence (Panjnad joins Indus)
            [70.20, 28.80],
            [70.03, 28.66],
            [69.87, 28.53],
            [69.71328, 28.41889],
        ],
    },

    # Ravi Branch (Thein-Ranjit Sagar -> Madhopur -> Jassar -> Shahdara -> Balloki)
    {
        "id": "thein_ranjit_sagar__balloki",
        "from_id": "thein_ranjit_sagar",
        "to_id": "balloki",
        "river": "Ravi",
        "waypoints": [
            [75.76540312, 32.48447018],
            [75.5943, 32.3614],  # Madhopur Headworks (India)
            [75.28, 32.23],
            [74.9500, 32.1000],  # Jassar (PMD Pakistan entry gauge)
            [74.66, 31.89],
            [74.45, 31.74],
            [74.2824, 31.6211],  # Shahdara (PMD Lahore gauge)
            [74.08, 31.40],
            [73.88617, 31.18996],
        ],
    },
    {
        "id": "balloki__sidhnai",
        "from_id": "balloki",
        "to_id": "sidhnai",
        "river": "Ravi",
        "waypoints": [
            [73.88617, 31.18996],
            [73.60, 31.05],
            [73.28, 30.92],
            [72.94, 30.79],
            [72.58, 30.68],
            [72.34, 30.62],
            [72.15742, 30.57219],
        ],
    },
    {
        "id": "sidhnai__panjnad",
        "from_id": "sidhnai",
        "to_id": "panjnad",
        "river": "Ravi",
        "waypoints": [
            [72.15742, 30.57219],
            [71.98, 30.58],
            [71.835, 30.575],  # Ravi-Chenab confluence near Ahmadpur Sial
            [71.68, 30.36],
            [71.50, 30.16],
            [71.36, 29.94],
            [71.24, 29.70],
            [71.13, 29.50],
            [71.02019, 29.34662],
        ],
    },

    # Beas & Sutlej Branch (Bhakra + Pong -> Harike -> Ganda Singh Wala -> Sulemanki)
    {
        "id": "gobind_sagar_bhakra__sulemanki",
        "from_id": "gobind_sagar_bhakra",
        "to_id": "sulemanki",
        "river": "Sutlej",
        "waypoints": [
            [76.53720479, 31.38855077],
            [76.42, 31.16],
            [76.12, 31.01],
            [75.72, 30.98],
            [75.34, 31.05],
            [74.9418, 31.1663],  # Harike Barrage (Beas + Sutlej Confluence)
            [74.62, 31.05],
            [74.5185, 31.0379],  # Ganda Singh Wala (PMD Pakistan entry gauge)
            [74.22, 30.72],
            [73.86636, 30.37811],
        ],
    },
    {
        "id": "pong__sulemanki",
        "from_id": "pong",
        "to_id": "sulemanki",
        "river": "Beas",
        "waypoints": [
            [76.05174080, 31.99344125],
            [75.80, 31.94],
            [75.60, 31.78],
            [75.40, 31.56],
            [75.18, 31.36],
            [74.9418, 31.1663],  # Harike Barrage (Beas joins Sutlej)
            [74.62, 31.05],
            [74.5185, 31.0379],  # Ganda Singh Wala (PMD Pakistan entry gauge)
            [74.22, 30.72],
            [73.86636, 30.37811],
        ],
    },
    {
        "id": "sulemanki__islam",
        "from_id": "sulemanki",
        "to_id": "islam",
        "river": "Sutlej",
        "waypoints": [
            [73.86636, 30.37811],
            [73.58, 30.24],
            [73.26, 30.10],
            [72.92, 29.96],
            [72.54905, 29.82704],
        ],
    },
    {
        "id": "islam__panjnad",
        "from_id": "islam",
        "to_id": "panjnad",
        "river": "Sutlej",
        "waypoints": [
            [72.54905, 29.82704],
            [72.18, 29.68],
            [71.82, 29.54],
            [71.48, 29.43],
            [71.22, 29.37],
            [71.02019, 29.34662],
        ],
    },
]

BASIN_LINKED_AREA_RING: list[list[float]] = [
    [71.50, 34.25],
    [73.15, 34.52],
    [74.35, 33.65],
    [76.10, 32.92],
    [77.08, 31.95],
    [76.95, 30.92],
    [75.15, 30.35],
    [74.25, 29.85],
    [72.85, 29.18],
    [71.35, 28.68],
    [70.15, 27.85],
    [69.35, 26.95],
    [68.92, 25.12],
    [67.78, 25.12],
    [67.48, 26.55],
    [68.18, 27.85],
    [69.15, 28.85],
    [70.25, 30.45],
    [70.72, 32.55],
    [71.15, 33.75],
    [71.50, 34.25],
]

FLY_TO_REGIONS: list[dict[str, Any]] = [
    {"id": "basin", "label": f"Full Basin ({len(BASIN_STATIONS)})", "bounds": [67.95, 25.20, 76.90, 34.35]},
    {"id": "upper_indus", "label": "Upper Indus & Kabul", "bounds": [70.65, 30.35, 73.15, 34.35]},
    {"id": "jhelum_chenab", "label": "Jhelum & Chenab", "bounds": [70.85, 29.20, 74.85, 33.45]},
    {"id": "ravi_sutlej", "label": "Ravi & Sutlej", "bounds": [70.85, 29.20, 76.75, 32.75]},
    {"id": "lower_indus", "label": "Lower Indus", "bounds": [67.95, 25.25, 71.25, 29.60]},
    {"id": "india_dams", "label": "India Reservoirs", "bounds": [75.35, 31.15, 76.90, 32.75]},
]


def _build_reverse_adj() -> dict[str, list[str]]:
    rev: dict[str, list[str]] = {s.id: [] for s in BASIN_STATIONS}
    for s in BASIN_STATIONS:
        for nxt in s.next_ids:
            rev[nxt].append(s.id)
    return rev


REVERSE_ADJ = _build_reverse_adj()


def trace_station_flow(station_id: str) -> dict[str, Any]:
    """Compute complete upstream sources, downstream flow order, and plain-language summary."""
    if station_id not in STATION_BY_ID:
        raise KeyError(f"Unknown basin station '{station_id}'")

    station = STATION_BY_ID[station_id]

    upstream_ids: list[str] = []
    seen_up = {station_id}
    q_up: deque[str] = deque([station_id])
    while q_up:
        curr = q_up.popleft()
        for prev in REVERSE_ADJ.get(curr, []):
            if prev not in seen_up:
                seen_up.add(prev)
                upstream_ids.append(prev)
                q_up.append(prev)

    downstream_ids: list[str] = []
    seen_dn = {station_id}
    q_dn: deque[str] = deque([station_id])
    while q_dn:
        curr = q_dn.popleft()
        for nxt in STATION_BY_ID[curr].next_ids:
            if nxt not in seen_dn:
                seen_dn.add(nxt)
                downstream_ids.append(nxt)
                q_dn.append(nxt)

    up_set = set(upstream_ids) | {station_id}
    dn_set = set(downstream_ids) | {station_id}
    upstream_segment_ids = [
        seg["id"]
        for seg in FLOW_SEGMENTS
        if seg["from_id"] in up_set and seg["to_id"] in up_set and seg["from_id"] != station_id
    ]
    downstream_segment_ids = [
        seg["id"]
        for seg in FLOW_SEGMENTS
        if seg["from_id"] in dn_set and seg["to_id"] in dn_set and seg["to_id"] != station_id
    ]

    dn_names = [STATION_BY_ID[i].name for i in downstream_ids]
    up_names = [STATION_BY_ID[i].name for i in upstream_ids]
    if not up_names and dn_names:
        journey_text = (
            f"Water originates or is regulated at {station.name} ({station.country}) on the {station.river} River "
            f"and flows downstream through {len(dn_names)} stations: {' → '.join(dn_names)}."
        )
    elif up_names and dn_names:
        immediate_in = [STATION_BY_ID[i].name for i in REVERSE_ADJ.get(station_id, [])]
        journey_text = (
            f"{station.name} receives inflows from {' & '.join(immediate_in)} "
            f"({len(up_names)} upstream stations) and routes onward through: {' → '.join(dn_names)}."
        )
    else:
        journey_text = (
            f"{station.name} is the final downstream station of the {len(BASIN_STATIONS)}-station network. "
            f"Combined flow from all {len(up_names)} upstream stations passes here before reaching the Arabian Sea."
        )

    return {
        "station_id": station_id,
        "station_name": station.name,
        "station_num": station.num,
        "category": station.category,
        "country": station.country,
        "river": station.river,
        "upstream_ids": upstream_ids,
        "downstream_ids": downstream_ids,
        "upstream_segment_ids": upstream_segment_ids,
        "downstream_segment_ids": downstream_segment_ids,
        "downstream_chain": [
            {
                "num": STATION_BY_ID[i].num,
                "id": i,
                "name": STATION_BY_ID[i].name,
                "river": STATION_BY_ID[i].river,
                "category": STATION_BY_ID[i].category,
                "country": STATION_BY_ID[i].country,
            }
            for i in downstream_ids
        ],
        "upstream_sources": [
            {
                "num": STATION_BY_ID[i].num,
                "id": i,
                "name": STATION_BY_ID[i].name,
                "river": STATION_BY_ID[i].river,
                "category": STATION_BY_ID[i].category,
                "country": STATION_BY_ID[i].country,
            }
            for i in upstream_ids
        ],
        "journey_summary": journey_text,
    }


def get_basin_network_payload() -> dict[str, Any]:
    """Build structured payload for the exact 21-point HydroVision Indus Basin network."""
    stations_out: list[dict[str, Any]] = []
    for st in BASIN_STATIONS:
        immediate_upstream = REVERSE_ADJ.get(st.id, [])
        trace = trace_station_flow(st.id)
        stations_out.append(
            {
                "num": st.num,
                "id": st.id,
                "name": st.name,
                "lat": st.lat,
                "lon": st.lon,
                "country": st.country,
                "category": st.category,
                "river": st.river,
                "river_color": RIVER_COLORS.get(st.river, "#38bdf8"),
                "source_agency": st.source_agency,
                "data_period": st.data_period,
                "short_role": st.short_role,
                "plain_explanation": st.plain_explanation,
                "max_level_ft": st.max_level_ft,
                "max_level_m": st.max_level_m,
                "has_upstream": st.has_upstream,
                "has_downstream": st.has_downstream,
                "flood_thresholds": (
                    {
                        "low": st.thresholds.low,
                        "medium": st.thresholds.medium,
                        "high": st.thresholds.high,
                        "very_high": st.thresholds.very_high,
                        "exceptionally_high": st.thresholds.exceptionally_high,
                    }
                    if st.thresholds
                    else None
                ),
                "water_level_status": st.water_level_status,
                "storage_bcm_status": st.storage_bcm_status,
                "immediate_upstream_ids": immediate_upstream,
                "immediate_downstream_ids": list(st.next_ids),
                "upstream_count": len(trace["upstream_ids"]),
                "downstream_count": len(trace["downstream_ids"]),
                "journey_summary": trace["journey_summary"],
            }
        )

    pk_points = sum(1 for s in stations_out if s["country"] == "Pakistan")
    in_points = sum(1 for s in stations_out if s["country"] == "India")
    storage_india = sum(1 for s in stations_out if s["category"] == "storage" and s["country"] == "India")
    storage_pakistan = sum(1 for s in stations_out if s["category"] == "storage" and s["country"] == "Pakistan")
    pass_through = sum(1 for s in stations_out if s["category"] == "pass_through")

    river_segments_out = [
        {
            "id": seg["id"],
            "from_id": seg["from_id"],
            "to_id": seg["to_id"],
            "from_name": STATION_BY_ID[seg["from_id"]].name,
            "to_name": STATION_BY_ID[seg["to_id"]].name,
            "river": seg["river"],
            "color": RIVER_COLORS.get(seg["river"], "#38bdf8"),
            "coordinates": seg["waypoints"],
        }
        for seg in FLOW_SEGMENTS
    ]

    basin_area_geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "layer": "basin_boundary",
                    "name": f"Indus Basin Monitoring Corridor ({len(BASIN_STATIONS)} Points)",
                    "description": (
                        f"Interconnected hydrological & meteorological network across "
                        f"{pk_points} Pakistan FFC stations (1982–2025) and {in_points} India CWC reservoirs (2001–2022)."
                    ),
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [BASIN_LINKED_AREA_RING],
                },
            }
        ],
    }

    lons = [s.lon for s in BASIN_STATIONS]
    lats = [s.lat for s in BASIN_STATIONS]
    bounds = [
        round(min(lons) - 0.35, 4),
        round(min(lats) - 0.25, 4),
        round(max(lons) + 0.35, 4),
        round(max(lats) + 0.28, 4),
    ]

    return {
        "network_name": f"Indus River Basin — {len(BASIN_STATIONS)}-Location HydroVision Network",
        "summary": {
            "total_points": len(BASIN_STATIONS),
            "pakistan_points": pk_points,
            "india_points": in_points,
            "storage_total": storage_india + storage_pakistan,
            "storage_india": storage_india,
            "storage_pakistan": storage_pakistan,
            "pass_through_total": pass_through,
            "edges_count": len(FLOW_SEGMENTS),
            "rivers_count": len(RIVER_COLORS),
            "simple_overview": (
                f"{storage_pakistan + storage_india} storage reservoirs ({storage_pakistan} Pakistan FFC: Tarbela, "
                f"Mangla, Chashma; {storage_india} India CWC: Bhakra, Pong, Ranjit Sagar) and {pass_through} river "
                f"discharge gauges across {len(RIVER_COLORS)} rivers (including Nowshera on the Kabul River)."
            ),
        },
        "bounds": bounds,
        "fly_to_regions": FLY_TO_REGIONS,
        "flood_status_legend": [
            {"key": k, **v}
            for k, v in FLOOD_STATUS_META.items()
            if k not in ("No Data", "Level Only (CWC)")
        ],
        "river_colors": RIVER_COLORS,
        "stations": stations_out,
        "segments": river_segments_out,
        "basin_area_geojson": basin_area_geojson,
    }
