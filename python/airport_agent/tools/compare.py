"""compare_airports: 2-6 airports side by side, with deterministic 'who is higher' contrasts (port of compare.ts)."""
from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, field_validator

from ..data.db import CARGO_CLASSES, PASSENGER_CLASSES, all_metrics, data_as_of, ltm_predicate, query
from ..scoring import score_airports
from .envelope import SOURCES, err, jround, ok, pct1, r1

Iata = Annotated[str, StringConstraints(pattern=r"^[A-Za-z]{3}$")]


class CompareInput(BaseModel):
    airports: list[Iata] = Field(min_length=2, max_length=6, description='2-6 IATA codes to compare, e.g. ["LAX", "SNA"]. Resolve names with resolve_airports first.')

    @field_validator("airports")
    @classmethod
    def upper(cls, v: list[str]) -> list[str]:
        return [s.upper() for s in v]


def _in(codes: list[str]) -> str:
    return ",".join("?" for _ in codes)


def compare_airports(airports: list[str]) -> dict:
    codes = list(dict.fromkeys(a.upper() for a in airports))
    if len(codes) < 2:
        return err("Need at least two distinct airports.")
    ltm = ltm_predicate()
    pc, cc = PASSENGER_CLASSES, CARGO_CLASSES
    vols = {r["iata"]: r for r in query(f"""
        SELECT ORIGIN AS iata, sum(DEPARTURES_PERFORMED) AS deps, sum(SEATS) AS seats, sum(PASSENGERS) AS pax
        FROM t100 WHERE CLASS IN ({_in(list(pc))}) AND SEATS > 0 AND ORIGIN_COUNTRY = 'US' AND {ltm} AND ORIGIN IN ({_in(codes)})
        GROUP BY 1""", [*pc, *codes])}
    cargo = {r["iata"]: r["deps"] for r in query(f"""
        SELECT ORIGIN AS iata, sum(DEPARTURES_PERFORMED) AS deps FROM t100
        WHERE CLASS IN ({_in(list(cc))}) AND {ltm} AND ORIGIN IN ({_in(codes)}) GROUP BY 1""", [*cc, *codes])}
    otps = {r["iata"]: r for r in query(f"""
        SELECT Origin AS iata, count(*) AS flights, avg(TaxiOut) AS avg_taxi, quantile_cont(TaxiOut, 0.9) AS p90_taxi,
               avg(DepDelayMinutes) AS avg_delay, avg(DepDel15::DOUBLE) AS pct15, avg(Cancelled::DOUBLE) AS pct_cx,
               sum(NASDelay) / nullif(sum(CarrierDelay + WeatherDelay + NASDelay + SecurityDelay + LateAircraftDelay), 0) AS nas
        FROM otp WHERE Origin IN ({_in(codes)}) GROUP BY 1""", codes)}

    missing = [c for c in codes if c not in vols]
    if missing:
        return err(f"No passenger-service data for: {', '.join(missing)}.", "Check the codes with resolve_airports.")

    metrics = all_metrics()
    scored = {s.iata: s for s in score_airports(metrics)}
    by_iata = {m.iata: m for m in metrics}

    rows = []
    for c in codes:
        m, v, o, s = by_iata[c], vols[c], otps.get(c), scored.get(c)
        rows.append({
            "iata": c, "name": m.name, "city": m.city, "state": m.state,
            "scale": {"passengers_12mo": jround(v["pax"]), "passenger_departures_12mo": jround(v["deps"]),
                      "avg_seats_per_departure": r1(v["seats"] / v["deps"]), "all_cargo_departures_12mo": jround(cargo.get(c) or 0)},
            "demand": {"load_factor_pct": pct1(v["pax"] / v["seats"]), "peak_month_load_factor_pct": pct1(m.peak_month_load_factor),
                       "pax_growth_yoy_pct": pct1(m.pax_growth_yoy), "seat_growth_yoy_pct": pct1(m.seat_growth_yoy)},
            "congestion": {
                "on_time_flights_in_sample": o["flights"], "on_time_coverage_pct": pct1(m.otp_coverage),
                "avg_taxi_out_min": r1(o["avg_taxi"]), "p90_taxi_out_min": r1(o["p90_taxi"]),
                "avg_departure_delay_min": r1(o["avg_delay"]), "pct_departures_delayed_15": pct1(o["pct15"]),
                "pct_cancelled": pct1(o["pct_cx"]), "nas_share_of_delay_pct": pct1(o["nas"]),
            } if o else None,
            "score": {"total": r1(s.score), "national_rank": s.national_rank, "confidence": s.confidence,
                      "components": {cc_.id: r1(cc_.score) for cc_ in s.components}} if s else None,
            "flags": [f"[{f.code}] {f.message}" for f in s.flags] if s else [],
        })

    def contrast(label: str, get, unit: str):
        vals = [(r["iata"], get(r)) for r in rows]
        vals = [(i, v) for i, v in vals if v is not None]
        if len(vals) < 2:
            return None
        srt = sorted(vals, key=lambda x: -x[1])
        hi, lo = srt[0], srt[-1]
        return {"measure": label, "unit": unit, "higher": hi[0], "lower": lo[0], "values": {i: r1(v) for i, v in vals},
                "ratio_high_to_low": r1(hi[1] / lo[1]) if lo[1] != 0 else None}

    cg = lambda r, k: (r["congestion"] or {}).get(k)  # noqa: E731
    contrasts = [x for x in [
        contrast("passengers_12mo", lambda r: r["scale"]["passengers_12mo"], "passengers"),
        contrast("load_factor", lambda r: r["demand"]["load_factor_pct"], "%"),
        contrast("avg_taxi_out", lambda r: cg(r, "avg_taxi_out_min"), "min"),
        contrast("p90_taxi_out", lambda r: cg(r, "p90_taxi_out_min"), "min"),
        contrast("avg_departure_delay", lambda r: cg(r, "avg_departure_delay_min"), "min"),
        contrast("pct_departures_delayed_15", lambda r: cg(r, "pct_departures_delayed_15"), "%"),
        contrast("congestion_component_score", lambda r: r["score"]["components"]["congestion"] if r["score"] else None, "0-100 percentile score"),
    ] if x]

    sizes = [r["scale"]["passenger_departures_12mo"] for r in rows]
    size_ratio = max(sizes) / min(sizes)
    return ok({"airports": rows, "contrasts": contrasts}, assumptions=[
        "Volumes are departing passengers on passenger service (T-100 classes F+L) over the last 12 months; load factor = passengers / seats.",
        "For all contrasts, a higher congestion value means MORE congested (longer taxi-out, more delay).",
        f"Congestion is measured on on-time-performance months available: {', '.join(data_as_of()['otp_months'])}.",
    ], caveats=[
        "On-time data covers large reporting carriers only (the on-time coverage share is listed for each airport), so smaller-carrier delays are missing.",
        "Taxi-out and delay measure ground and departure-flow congestion, not runway or terminal capacity.",
        *([f"The airports differ a lot in scale (up to {r1(size_ratio)}x in departures); per-flight measures are comparable, but total delay burden is larger at the bigger airport."] if size_ratio >= 3 else []),
        *(["Some airports have no on-time sample, so their congestion is not shown."] if any(r["congestion"] is None for r in rows) else []),
    ], sources=[SOURCES["t100"], SOURCES["otp"]])
