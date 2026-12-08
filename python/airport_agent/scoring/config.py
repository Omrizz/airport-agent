"""The scoring model. Everything an analyst might want to argue about lives here (port of src/scoring/config.ts).

All metrics are oriented so that HIGHER = stronger case for terminal investment.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Literal

from ..data.db import AirportMetrics

Unit = Literal["pct", "min", "count", "ratio"]


@dataclass(frozen=True)
class MetricSpec:
    id: str
    label: str
    unit: Unit
    weight: float  # relative weight inside its component
    value: Callable[[AirportMetrics], float | None]


@dataclass(frozen=True)
class ComponentSpec:
    id: str
    label: str
    weight: float  # relative weight in the overall score
    metrics: tuple[MetricSpec, ...]


def growth_cagr(m: AirportMetrics, years: int = 10) -> float | None:
    a, b = m.taf_enpl_2025, m.taf_enpl_2035
    if a is None or b is None or a < 50_000 or b <= 0:
        return None
    return (b / a) ** (1 / years) - 1


def _diff(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else a - b


COMPONENTS: tuple[ComponentSpec, ...] = (
    ComponentSpec("demand_pressure", "Demand pressure", 0.30, (
        MetricSpec("load_factor", "Load factor (12 mo)", "pct", 0.4, lambda m: m.load_factor),
        MetricSpec("peak_month_load_factor", "Peak-month load factor", "pct", 0.3, lambda m: m.peak_month_load_factor),
        MetricSpec("demand_supply_gap", "Passenger growth minus seat growth", "pct", 0.3,
                   lambda m: _diff(m.pax_growth_yoy, m.seat_growth_yoy)),
    )),
    ComponentSpec("congestion", "Congestion", 0.25, (
        MetricSpec("p90_taxi_out", "P90 taxi-out time", "min", 0.4, lambda m: m.p90_taxi_out_min),
        MetricSpec("pct_dep_delayed_15", "Departures delayed 15+ min", "pct", 0.4, lambda m: m.pct_dep_delayed_15),
        MetricSpec("nas_delay_share", "Share of delay minutes from air-system/volume (NAS)", "pct", 0.2,
                   lambda m: m.nas_delay_share),
    )),
    ComponentSpec("growth", "Growth outlook", 0.25, (
        MetricSpec("pax_growth_yoy", "Passenger growth, last 12 mo vs prior", "pct", 0.5, lambda m: m.pax_growth_yoy),
        MetricSpec("taf_cagr_10y", "FAA forecast enplanement growth, 10-yr CAGR", "pct", 0.5, growth_cagr),
    )),
    ComponentSpec("scale", "Size of prize", 0.20, (
        MetricSpec("forecast_added_enplanements", "FAA forecast added enplanements by 2035", "count", 0.6,
                   lambda m: None if m.taf_enpl_2025 is None or m.taf_enpl_2035 is None
                   else max(0.0, m.taf_enpl_2035 - m.taf_enpl_2025)),
        MetricSpec("ltm_pax", "Passengers (12 mo)", "count", 0.4, lambda m: m.ltm_pax),
    )),
)

DEFAULT_WEIGHTS: dict[str, float] = {c.id: c.weight for c in COMPONENTS}

# Peer set: only airports with real scheduled traffic and a full year of data are ranked.
UNIVERSE = {"min_ltm_pax": 300_000, "min_months_covered": 10}

LOW_OTP_COVERAGE = 0.6  # OTP covers only large reporting carriers; below this share of T-100 departures we warn
MIN_OTP_MONTHS = 6  # fewer OTP months means congestion may reflect one season

# Editorial (not data-derived) caveats: the terminal is not the binding constraint.
EDITORIAL_CONSTRAINTS: dict[str, str] = {
    "SFO": "Closely spaced parallel runways and fog limit arrivals; a bigger terminal may not raise throughput.",
    "LGA": "Slot-controlled and runway/footprint constrained; added terminal capacity cannot add many more flights.",
    "DCA": "Slot- and perimeter-rule-controlled; flights are capped by policy, not by the terminal.",
}
