"""demand_gap: evidence about unmet or constrained demand at one airport, as proxies (port of demandGap.ts)."""
from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from ..data.db import PASSENGER_CLASSES, all_metrics, fmt_idx, latest_idx, ltm_predicate, query
from ..scoring import EDITORIAL_CONSTRAINTS, score_airports
from .envelope import SOURCES, err, jround, ok, pct1, r1


class DemandGapInput(BaseModel):
    airport: str = Field(pattern=r"^[A-Za-z]{3}$", description="IATA code, e.g. SFO.")
    target_load_factor: float | None = Field(default=None, ge=0.6, le=0.95, description="Load factor above which seats are treated as 'full' (default 0.85, an industry rule of thumb). A stated assumption, not a measurement.")
    nearby_miles: int | None = Field(default=None, ge=10, le=150, description="Radius for nearby alternative airports (default 60 miles).")

    @field_validator("airport")
    @classmethod
    def upper(cls, v: str) -> str:
        return v.upper()


def demand_gap(airport: str, target_load_factor: float | None = None, nearby_miles: int | None = None) -> dict:
    airport = airport.upper()
    target = target_load_factor or 0.85
    radius = nearby_miles or 60
    latest = latest_idx()
    monthly = query(f"""
        SELECT YEAR*12+MONTH-1 AS ym, sum(SEATS) AS seats, sum(PASSENGERS) AS pax, sum(DEPARTURES_PERFORMED) AS deps
        FROM t100 WHERE ORIGIN = ? AND CLASS IN (?, ?) AND SEATS > 0 AND {ltm_predicate()} GROUP BY 1 ORDER BY 1""",
                    [airport, *PASSENGER_CLASSES])
    if not monthly:
        return err(f"No passenger-service data for {airport}.", "Check the code with resolve_airports.")

    months = [{"month": fmt_idx(m["ym"]), "load_factor_pct": pct1(m["pax"] / m["seats"]), "seats": jround(m["seats"]),
               "passengers": jround(m["pax"]), "above_target": m["pax"] / m["seats"] > target,
               "shortfall_seats": max(0, jround(m["pax"] / target - m["seats"]))} for m in monthly]
    seats = sum(m["seats"] for m in monthly)
    shortfall = sum(m["shortfall_seats"] for m in months)

    metrics = all_metrics()
    me = next(m for m in metrics if m.iata == airport)
    s = next((x for x in score_airports(metrics) if x.iata == airport), None)

    def pct_of(mid: str):
        if not s:
            return None
        return next((m.percentile for c in s.components for m in c.metrics if m.id == mid), None)

    nearby = query("""
        SELECT b.iata, b.name, round(3959 * acos(least(1, greatest(-1,
                 sin(radians(a.lat)) * sin(radians(b.lat)) + cos(radians(a.lat)) * cos(radians(b.lat)) * cos(radians(b.lon - a.lon)))))) AS miles
        FROM airports_ref a, airports_ref b
        WHERE a.iata = ? AND b.iata <> a.iata AND b.lat IS NOT NULL AND a.lat IS NOT NULL
        ORDER BY miles LIMIT 40""", [airport])
    by = {m.iata: m for m in metrics}
    near = [{"iata": n["iata"], "name": by[n["iata"]].name or n["name"], "miles_away": n["miles"],
             "passengers_12mo": jround(by[n["iata"]].ltm_pax), "load_factor_pct": pct1(by[n["iata"]].load_factor),
             "pax_growth_yoy_pct": pct1(by[n["iata"]].pax_growth_yoy), "p90_taxi_out_min": r1(by[n["iata"]].p90_taxi_out_min)}
            for n in nearby if n["miles"] <= radius and n["iata"] in by and (by[n["iata"]].ltm_pax or 0) >= 300_000]

    pg, sg = me.pax_growth_yoy, me.seat_growth_yoy
    evidence: list[str] = []
    if me.load_factor is not None:
        p = pct_of("load_factor")
        evidence.append(f"Seats were {pct1(me.load_factor)}% full on average over the last 12 months" + (f" (higher than {jround(p)}% of scored US airports)" if p is not None else "") + ".")
    hot = [m for m in months if m["above_target"]]
    hot_list = ", ".join(f"{m['month']}: {m['load_factor_pct']}%" for m in hot)
    evidence.append(f"{len(hot)} of {len(months)} months exceeded {pct1(target)}% load factor ({hot_list})." if hot
                    else f"No month exceeded {pct1(target)}% load factor.")
    if pg is not None and sg is not None:
        evidence.append(f"Passengers changed {pct1(pg)}% year over year versus {pct1(sg)}% for seats offered"
                        + (": demand growing faster than supply." if pg > sg else ": supply growing at least as fast as demand."))
    if me.p90_taxi_out_min is not None:
        p = pct_of("p90_taxi_out")
        evidence.append(f"Ground congestion: P90 taxi-out {r1(me.p90_taxi_out_min)} min" + (f" (higher than {jround(p)}% of scored airports)" if p is not None else "")
                        + f"; {pct1(me.pct_dep_delayed_15)}% of reporting-carrier departures delayed 15+ min.")
    spare = [n for n in near if n["load_factor_pct"] is not None and me.load_factor is not None and n["load_factor_pct"] < me.load_factor * 100 - 3]
    if spare:
        spare_list = ", ".join(f"{n['iata']} {n['load_factor_pct']}%" for n in spare)
        evidence.append(f"Nearby airports have lower load factors ({spare_list}), consistent with some demand already spilling to them.")

    constraint = EDITORIAL_CONSTRAINTS.get(airport)
    data = {
        "airport": airport, "name": me.name, "window": f"{fmt_idx(latest - 11)} to {fmt_idx(latest)}",
        "headline": {"load_factor_pct": pct1(me.load_factor), "peak_month_load_factor_pct": pct1(me.peak_month_load_factor),
                     "months_above_target": len(hot), "target_load_factor_pct": pct1(target)},
        "seat_shortfall_proxy": {"seats_needed_to_bring_months_to_target": shortfall, "pct_of_annual_seats": r1(100 * shortfall / seats),
                                 "basis": f"sum over months of max(0, passengers / {target} - seats)"},
        "growth": {"passengers_yoy_pct": pct1(pg), "seats_yoy_pct": pct1(sg)},
        "monthly": months,
        "nearby_alternatives": near,
        "evidence": evidence,
        **({"editorial_constraint": constraint} if constraint else {}),
        "cannot_be_measured_here": ["True unconstrained demand (travellers who never booked or chose another mode)", "Fare levels and yield (airfare data such as DB1B is not loaded)",
                                    "Denied boarding, waitlists or gate/slot constraints", "Cargo or international origin-destination demand beyond what appears in T-100 segments"],
    }
    return ok(data, assumptions=[
        f'"Unmet demand" is not directly observable. This tool reports PROXIES: seats full above {pct1(target)}% load factor, demand growing faster than seats, ground congestion, and spill to nearby airports.',
        f"The seat shortfall proxy asks how many extra seats would have been needed to keep every month at or below {pct1(target)}% load factor. {pct1(target)}% is a rule-of-thumb assumption.",
    ], caveats=[
        "Load factor above the target does not prove customers were turned away; airlines also fill planes by pricing.",
        *([f"Congestion rests on {int(me.otp_months)} month(s) of on-time data and may reflect one season."] if me.otp_months is not None and me.otp_months < 6 else []),
        *(["The airport has a hand-written note that its binding constraint may not be the terminal (see editorial_constraint)."] if constraint else []),
    ], sources=[SOURCES["t100"], SOURCES["otp"], SOURCES["oa"]])
