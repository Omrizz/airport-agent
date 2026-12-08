"""Financial scenario assumptions. NOT part of the investment score (port of src/finance/config.ts).

Every number is an assumption anchored on a cited figure. Units: per ENPLANEMENT (one boarding passenger),
the unit FAA CATS reports in. Capital cost is per added ANNUAL enplanement of capacity.
"""
from __future__ import annotations

import csv
from functools import lru_cache

from ..data.db import SNAPSHOT_DIR

SCENARIOS = [
    {"id": "optimistic", "label": "Optimistic", "revenue_per_enplanement": 48.69, "opex_per_enplanement": 23.85, "capex_per_added_enplanement": 415,
     "basis": "Revenue and cost like Boston (FAA CATS FY2025). Build cost like Newark Terminal A measured against its gross new capacity ($2.7B for 13M+ passengers a year, about $208 per annual passenger, $415 per enplanement)."},
    {"id": "base", "label": "Base", "revenue_per_enplanement": 34.28, "opex_per_enplanement": 21.54, "capex_per_added_enplanement": 510,
     "basis": "US national averages for all filing airports (FAA CATS FY2025). Build cost like Orlando Terminal C ($2.8B for 10-12M added passengers a year, about $254 per annual passenger, $510 per enplanement)."},
    {"id": "conservative", "label": "Conservative", "revenue_per_enplanement": 27.45, "opex_per_enplanement": 18.63, "capex_per_added_enplanement": 1350,
     "basis": "Revenue and cost like Portland, Maine (FAA CATS FY2025). Build cost like Newark Terminal A measured against only the capacity it added over the terminal it replaced ($2.7B for about 4M added passengers a year, $675 per annual passenger, $1,350 per enplanement)."},
]

# FY2025 FAA CATS Form 127 figures, per enplanement, for airports looked up by hand. Reference only.
AIRPORT_REFERENCE = {
    "ATL": {"revenue_per_enplanement": 13.82, "opex_per_enplanement": 9.11, "enplanements": 53_399_519},
    "BOS": {"revenue_per_enplanement": 48.69, "opex_per_enplanement": 23.85, "enplanements": 21_823_395},
    "LAX": {"revenue_per_enplanement": 54.35, "opex_per_enplanement": 27.06, "enplanements": 37_671_297},
    "JFK": {"revenue_per_enplanement": 64.40, "opex_per_enplanement": 34.49, "enplanements": 31_208_836},
    "PWM": {"revenue_per_enplanement": 27.45, "opex_per_enplanement": 18.63, "enplanements": 1_278_219},
    "SNA": {"revenue_per_enplanement": 33.93, "opex_per_enplanement": 22.69, "enplanements": 5_469_903},
}

FORECAST_YEAR = 2035
DEFAULT_SHARE_OF_GROWTH = 1.0
DEFAULT_HORIZON_YEARS = 25

FINANCE_SOURCES = [
    "US national FY2025: operating revenue $34.28 and operating expense (excl. depreciation) $21.54 per enplanement, from FAA CATS Form 127 as summarised by DWU, dwuconsulting.com/videos/dwu-data-briefing-fifteen-years-of-airport-finance",
    "Airport FY2025 figures (ATL, BOS, LAX, JFK, PWM, SNA): FAA CATS Form 127 as shown on dwuconsulting.com/airports/<code> (per-enplanement values calculated by DWU from the filed line items)",
    "Orlando Terminal C: $2.8B, 15 gates, adds 10-12M passengers a year, constructconnect.com (Oct 2022)",
    "Newark Terminal A: $2.7B, capacity above 13M a year versus 9M for the old terminal, constructiondive.com (2023)",
]


@lru_cache(maxsize=1)
def filed_figures() -> dict[str, dict]:
    """Per-airport FY2025 filed figures, read from snapshot/airport_finance_fy2025.csv (the same file the TS app's figures came from)."""
    path = SNAPSHOT_DIR / "airport_finance_fy2025.csv"
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8") as f:
        return {r["iata"]: {"fiscal_year": int(r["fiscal_year"]), "enplanements": int(r["enplanements"]),
                            "revenue_usd_k": int(r["operating_revenue_usd_k"]), "opex_usd_k": int(r["opex_ex_depr_usd_k"])}
                for r in csv.DictReader(f)}
