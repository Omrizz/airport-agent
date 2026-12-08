"""estimate_upside: illustrative dollar scenarios, kept OUT of the score (port of estimateUpside.ts)."""
from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from ..data.db import all_metrics
from ..finance.config import AIRPORT_REFERENCE, DEFAULT_HORIZON_YEARS, DEFAULT_SHARE_OF_GROWTH, FINANCE_SOURCES, FORECAST_YEAR, SCENARIOS, filed_figures
from ..finance.upside import compute_scenario
from .envelope import err, jround, ok


class CustomAssumptions(BaseModel):
    revenue_per_enplanement: float | None = Field(default=None, ge=0, le=200)
    opex_per_enplanement: float | None = Field(default=None, ge=0, le=200)
    capex_per_added_enplanement: float | None = Field(default=None, ge=0, le=5000)


class EstimateUpsideInput(BaseModel):
    airport: str = Field(pattern=r"^[A-Za-z]{3}$", description="IATA code, e.g. BOS.")
    share_of_forecast_growth: float | None = Field(default=None, ge=0.05, le=1, description="Share (0.05-1) of the FAA-forecast added passengers that depends on the new capacity. Default 1 (all of it), which is an upper bound; lower it if existing capacity could absorb part of the growth.")
    horizon_years: int | None = Field(default=None, ge=5, le=40, description="Years used for the breakeven build cost (default 25).")
    custom: CustomAssumptions | None = Field(default=None, description="The user's own assumptions in US dollars, per enplanement. Missing values use the base scenario. Adds a 'custom' scenario.")

    @field_validator("airport")
    @classmethod
    def upper(cls, v: str) -> str:
        return v.upper()


def estimate_upside(airport: str, share_of_forecast_growth: float | None = None, horizon_years: int | None = None, custom: dict | None = None) -> dict:
    airport = airport.upper()
    share = share_of_forecast_growth or DEFAULT_SHARE_OF_GROWTH
    horizon = horizon_years or DEFAULT_HORIZON_YEARS
    me = next((m for m in all_metrics() if m.iata == airport), None)
    if not me:
        return err(f"No data for {airport}.", "Only airports in the scored peer set (at least 300,000 departing passengers a year) have forecasts here. Check the code with resolve_airports.")
    a, b = me.taf_enpl_2025, me.taf_enpl_2035
    if a is None or b is None:
        return err(f"No FAA forecast for {airport}.", "The financial scenarios need the FAA Terminal Area Forecast; this airport has none.")
    added = b - a
    if added <= 0:
        return err(f"The FAA forecast shows no passenger growth at {airport} by {FORECAST_YEAR}.", "There is no added demand to put a dollar figure on.")

    run = lambda s: compute_scenario(s, added, share, horizon)  # noqa: E731
    scenarios = [run(s) for s in SCENARIOS]
    base = next(s for s in SCENARIOS if s["id"] == "base")
    if custom:
        c = {k: v for k, v in custom.items() if v is not None}
        scenarios.append(run({"id": "custom", "label": "Custom (user assumptions)",
                              **{k: c.get(k, base[k]) for k in ("revenue_per_enplanement", "opex_per_enplanement", "capex_per_added_enplanement")},
                              "basis": "Values supplied by the user; any value not supplied uses the base scenario."}))

    # The airport's own filed figures replace the generic revenue and cost where we have them.
    filed = filed_figures().get(airport)
    ref = AIRPORT_REFERENCE.get(airport)
    own = ({"revenue": filed["revenue_usd_k"] * 1000 / filed["enplanements"], "opex": filed["opex_usd_k"] * 1000 / filed["enplanements"], "enplanements": filed["enplanements"]} if filed
           else {"revenue": ref["revenue_per_enplanement"], "opex": ref["opex_per_enplanement"], "enplanements": ref["enplanements"]} if ref else None)
    own_scenario = run({"id": "airport_own_fy2025", "label": f"{airport} at its own FY2025 revenue and cost", "revenue_per_enplanement": own["revenue"],
                        "opex_per_enplanement": own["opex"], "capex_per_added_enplanement": base["capex_per_added_enplanement"],
                        "basis": f"{airport}'s own FAA CATS FY2025 revenue and cost per enplanement (cost before depreciation), with the base build cost, which is not airport-specific."}) if own else None

    return ok({
        "airport": airport, "name": me.name,
        "forecast": {"enplanements_2025": jround(a), "enplanements_2035": jround(b), "added_enplanements_by_2035": jround(added),
                     "share_of_growth_counted": share, "forecast_year": FORECAST_YEAR},
        "revenue_and_cost_source": "airport_filed" if own_scenario else "benchmark",
        "source_note": (f"Headline scenario uses {airport}'s own filed FY2025 revenue and cost per passenger; the optimistic, base and conservative scenarios are generic benchmarks for comparison."
                        if own_scenario else f"No filed figures for {airport} were loaded, so only generic benchmark scenarios are shown."),
        "scenarios": scenarios,
        "airport_own_figures": {"fy2025_cats": {"revenue_per_enplanement": jround(own["revenue"] * 100) / 100, "opex_per_enplanement": jround(own["opex"] * 100) / 100,
                                                "enplanements": own["enplanements"]}, "scenario": own_scenario} if own_scenario else None,
        "reading_guide": "Payback is capital cost divided by added annual operating profit (before depreciation and debt service) at the 2035 run rate. Breakeven build cost is the most the project could cost per added annual enplanement and still be repaid by operating profit within the horizon; compare it with each scenario's build cost.",
    }, assumptions=[
        f"Illustrative scenarios, not a valuation or a forecast. Added passengers are the FAA forecast growth from FY2025 to {FORECAST_YEAR}, scaled by the share the project is assumed to enable ({jround(share * 100)}%).",
        "Revenue and operating cost per added passenger equal the scenario's average per-enplanement figures (FAA CATS FY2025). Operating cost excludes depreciation.",
        "Capital cost per added annual enplanement comes from two recent large-hub terminal projects (Orlando, Newark). Two annual passengers are counted as one enplanement.",
        "Payback ignores ramp-up, discounting, inflation, grants, passenger facility charges and how the project would be financed.",
    ], caveats=[
        "These scenarios are identical for every airport except for the number of added passengers, so the payback years do not rank airports; the dollar upside scales with forecast growth. Use the investment score to rank.",
        "Revenue per passenger varies widely between airports (FY2025 FAA CATS: $13.82 at Atlanta to $64.40 at JFK), so any generic figure can be far off for one airport.",
        "Filed figures are one fiscal year of airport-wide averages; revenue and cost on added passengers can differ, and large hubs include non-passenger income such as parking and cargo. Where an airport already loses money before depreciation, expansion at its current economics does not pay back.",
        "Build-cost anchors are two large-hub megaprojects from 2022-23. Costs at small airports, or for renovations rather than new terminals, can be very different.",
        "Counting all forecast growth as dependent on the project is an upper bound; if the existing terminal can absorb part of it, lower the share.",
        "Airline rates at many airports are set to recover capital costs, so a project's revenue can partly reflect cost recovery rather than profit.",
        "This estimate is separate from the investment score and is not used in it.",
    ], sources=FINANCE_SOURCES)
