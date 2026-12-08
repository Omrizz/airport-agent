"""route_mix: distance and service-type breakdown of departures from one airport (port of routeMix.ts)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from ..data.db import CARGO_CLASSES, PASSENGER_CLASSES, ltm_predicate, query
from .envelope import SOURCES, err, jround, ok, pct1


class RouteMixInput(BaseModel):
    airport: str = Field(pattern=r"^[A-Za-z]{3}$", description="IATA code of the ORIGIN airport, e.g. ANC.")
    service: Literal["passenger", "cargo", "all"] | None = Field(default=None, description='Which flights to count. Default "passenger" (scheduled + non-scheduled passenger/combination). "cargo" = all-cargo only.')
    long_haul_miles: int | None = Field(default=None, ge=100, le=9000, description="Distance at/above which a flight counts as long-haul. Default 3000 statute miles. There is no official definition, so state this choice.")
    year: int | None = Field(default=None, ge=2024, le=2026, description="Calendar year instead of the default last-12-months window.")

    @field_validator("airport")
    @classmethod
    def upper(cls, v: str) -> str:
        return v.upper()


BANDS = [("under 500 mi", 0, 500), ("500-1,499 mi", 500, 1500), ("1,500-2,999 mi", 1500, 3000),
         ("3,000-3,999 mi", 3000, 4000), ("4,000+ mi", 4000, 99999)]


def route_mix(airport: str, service: str | None = None, long_haul_miles: int | None = None, year: int | None = None) -> dict:
    airport = airport.upper()
    service = service or "passenger"
    threshold = int(long_haul_miles or 3000)
    classes = list(PASSENGER_CLASSES if service == "passenger" else CARGO_CLASSES if service == "cargo" else PASSENGER_CLASSES + CARGO_CLASSES)
    cls_in = ",".join("?" for _ in classes)
    window = f"YEAR = {int(year)}" if year else ltm_predicate()
    window_label = f"calendar year {year}{' (January-July only)' if year == 2026 else ''}" if year else "last 12 months"
    base = f"FROM t100 WHERE ORIGIN = ? AND DEPARTURES_PERFORMED > 0 AND {window}"
    pc_in = ",".join("?" for _ in PASSENGER_CLASSES)

    band_case = " ".join(f"WHEN DISTANCE >= {lo} AND DISTANCE < {hi} THEN '{lbl}'" for lbl, lo, hi in BANDS)
    bands = {r["band"]: r for r in query(f"""
        SELECT CASE {band_case} END AS band, sum(DEPARTURES_PERFORMED) AS deps, sum(PASSENGERS) AS pax, sum(SEATS) AS seats
        {base} AND CLASS IN ({cls_in}) GROUP BY 1""", [airport, *classes])}
    total = sum(b["deps"] for b in bands.values())
    if not total:
        n = query(f"SELECT count(*) AS n {base}", [airport])[0]["n"]
        return err(f"No {service} departures found from {airport} in the {window_label}.",
                   f'{airport} has other service types; try service "all" or "cargo".' if n else "Check the airport code.")
    total_pax = sum(b["pax"] for b in bands.values())

    sens = query(f"""
        SELECT t, sum(CASE WHEN DISTANCE >= t THEN DEPARTURES_PERFORMED ELSE 0 END) / sum(DEPARTURES_PERFORMED) AS deps_share,
               CASE WHEN sum(PASSENGERS) > 0 THEN sum(CASE WHEN DISTANCE >= t THEN PASSENGERS ELSE 0 END) / sum(PASSENGERS) END AS pax_share
        FROM t100 CROSS JOIN (VALUES (1500), (2000), (2500), (3000), (3500), (4000)) AS th(t)
        WHERE ORIGIN = ? AND DEPARTURES_PERFORMED > 0 AND {window} AND CLASS IN ({cls_in})
        GROUP BY t ORDER BY t""", [airport, *classes])

    at = query(f"""
        SELECT sum(CASE WHEN DISTANCE >= ? THEN DEPARTURES_PERFORMED ELSE 0 END) AS deps,
               sum(CASE WHEN DISTANCE >= ? THEN PASSENGERS ELSE 0 END) AS pax,
               sum(CASE WHEN DEST_COUNTRY <> 'US' THEN DEPARTURES_PERFORMED ELSE 0 END) AS intl
        {base} AND CLASS IN ({cls_in})""", [threshold, threshold, airport, *classes])[0]

    mix = {r["kind"]: r for r in query(f"""
        SELECT CASE WHEN CLASS IN ({pc_in}) THEN 'passenger/combination' ELSE 'all-cargo' END AS kind,
               sum(DEPARTURES_PERFORMED) AS deps, sum(FREIGHT) / 2000 AS freight_tons, sum(PASSENGERS) AS pax
        {base} GROUP BY 1""", [*PASSENGER_CLASSES, airport])}

    top = query(f"""
        SELECT DEST AS dest, any_value(DEST_CITY_NAME) AS city, any_value(DISTANCE) AS miles, sum(DEPARTURES_PERFORMED) AS deps, sum(PASSENGERS) AS pax
        {base} AND CLASS IN ({cls_in}) AND DISTANCE >= ? GROUP BY 1 ORDER BY deps DESC LIMIT 8""", [airport, *classes, threshold])

    cargo_deps = (mix.get("all-cargo") or {}).get("deps") or 0
    pax_deps = (mix.get("passenger/combination") or {}).get("deps") or 0

    # The same long-haul share under each scope, so the answer never has to guess how cargo changes it.
    by_kind = {r["kind"]: r for r in query(f"""
        SELECT CASE WHEN CLASS IN ({pc_in}) THEN 'passenger' ELSE 'cargo' END AS kind,
               sum(DEPARTURES_PERFORMED) AS deps, sum(CASE WHEN DISTANCE >= ? THEN DEPARTURES_PERFORMED ELSE 0 END) AS lh
        {base} GROUP BY 1""", [*PASSENGER_CLASSES, threshold, airport])}

    def share(deps, lh):
        return pct1((lh or 0) / deps) if deps else None

    scope_cmp = {
        "passenger_flights_pct": share((by_kind.get("passenger") or {}).get("deps"), (by_kind.get("passenger") or {}).get("lh")),
        "all_cargo_flights_pct": share((by_kind.get("cargo") or {}).get("deps"), (by_kind.get("cargo") or {}).get("lh")),
        "all_flights_pct": share(sum(b["deps"] for b in by_kind.values()), sum(b["lh"] for b in by_kind.values())),
    }

    long_haul = {"departures": jround(at["deps"]), "pct_of_departures": pct1(at["deps"] / total)}
    if service != "cargo":
        long_haul |= {"passengers": jround(at["pax"]), "pct_of_passengers": pct1(at["pax"] / total_pax) if total_pax else None}

    if cargo_deps > pax_deps:
        cargo_cav = [f"{airport} has more all-cargo departures ({jround(cargo_deps)}) than passenger ones ({jround(pax_deps)}), so the answer depends heavily on whether cargo is included: {scope_cmp['passenger_flights_pct']}% of passenger flights, {scope_cmp['all_cargo_flights_pct']}% of all-cargo flights and {scope_cmp['all_flights_pct']}% of all flights are long-haul at this threshold."]
    elif cargo_deps > 0:
        cargo_cav = [f"Including all-cargo flights, {scope_cmp['all_flights_pct']}% of all departures are long-haul (passenger flights alone: {scope_cmp['passenger_flights_pct']}%)."]
    else:
        cargo_cav = []

    scope_txt = ("passenger/combination flights (T-100 classes F+L), departures from the airport" if service == "passenger"
                 else "all-cargo flights (classes G+P)" if service == "cargo" else "passenger and all-cargo flights combined")
    return ok({
        "airport": airport, "service": service, "window": window_label, "long_haul_threshold_miles": threshold,
        "departures_counted": jround(total),
        "long_haul": long_haul,
        "threshold_sensitivity": [{"miles": s["t"], "pct_of_departures": pct1(s["deps_share"]),
                                   "pct_of_passengers": None if s["pax_share"] is None or service == "cargo" else pct1(s["pax_share"])} for s in sens],
        "distance_bands": [{"band": lbl, "departures": jround(bands[lbl]["deps"]), "pct_of_departures": pct1(bands[lbl]["deps"] / total),
                            "pct_of_passengers": pct1(bands[lbl]["pax"] / total_pax) if total_pax and service != "cargo" else None}
                           for lbl, _, _ in BANDS if lbl in bands],
        "international_pct_of_departures": pct1(at["intl"] / total),
        "long_haul_share_by_scope_pct": scope_cmp,
        "service_mix_all_flights": {"passenger_departures": jround(pax_deps), "all_cargo_departures": jround(cargo_deps),
                                    "all_cargo_freight_tons": jround((mix.get("all-cargo") or {}).get("freight_tons") or 0)},
        "top_long_haul_destinations": [{"dest": t["dest"], "city": t["city"], "miles": jround(t["miles"]), "departures": jround(t["deps"]),
                                        "passengers": jround(t["pax"])} for t in top],
    }, assumptions=[
        f'"Long-haul" = nonstop segment distance of {threshold}+ statute miles. There is no official definition; the sensitivity breakdown (1,500 to 4,000 miles) shows how the answer moves.',
        f"Scope = {scope_txt}; window = {window_label}.",
        "Share is by departures performed on nonstop segments; the passenger share weights each segment by passengers carried.",
    ], caveats=[
        *cargo_cav,
        "Segment distance is the nonstop leg flown, not the passenger's full trip; a connecting passenger counts on each leg.",
        "Only direct departures from this airport are counted (origin = this airport).",
    ], sources=[SOURCES["t100"]])
