"""resolve_airports: free text -> airport codes, a state, or a region. Deterministic (port of resolve.ts)."""
from __future__ import annotations

import re

from pydantic import BaseModel, Field

from ..data.db import query
from ..data.regions import METRO_ALIASES, STATE_NAMES, find_region, find_state, norm
from .envelope import SOURCES, ok


class ResolveInput(BaseModel):
    query: str = Field(min_length=1, description="Free text the user used: an airport code (SFO), name (John Wayne), city, metro (LA, Bay Area), US state, or region (New England).")


_STOP = {"airport", "international", "intl", "regional", "the", "of", "at", "field", "municipal"}


def _lookup(codes: list[str], why: str) -> list[dict]:
    if not codes:
        return []
    rows = query(f"""
        SELECT r.iata, coalesce(r.name, m.name) AS name, coalesce(r.city, m.city) AS city, r.state, m.ltm_pax
        FROM airports_ref r LEFT JOIN airport_metrics m USING (iata)
        WHERE r.iata IN ({','.join('?' for _ in codes)})""", codes)
    by = {r["iata"]: r for r in rows}
    return [{**by[c], "why": why} for c in codes if c in by]


def resolve_airports(query_text: str) -> dict:
    raw = query_text.strip()
    t = norm(raw)

    # 1. Named region ("New England", "Pacific Northwest")
    region = find_region(raw)
    if region:
        states = region["states"]
        n = query(f"SELECT count(*) AS n FROM airport_metrics WHERE state IN ({','.join('?' for _ in states)}) AND ltm_pax > 0", states)[0]["n"]
        note = f" {region['note']}." if region["note"] else ""
        return ok({"kind": "region", "region": region["name"], "states": states, "airports_with_service": n, "ambiguous": False,
                   "next_step": "Call rank_airports with this region to score and rank its airports."},
                  assumptions=[f'"{raw}" interpreted as: {", ".join(states)}.{note}'], sources=[SOURCES["oa"]])

    # 2. Metro alias (checked before state so "LA" and "New York" work), 3. state
    alias = METRO_ALIASES.get(t)
    state = find_state(raw)
    if alias:
        codes, note = alias
        data = {"kind": "metro", "matches": _lookup(codes, "metro alias"), "ambiguous": len(codes) > 1 or bool(state)}
        if state:
            data["also_could_mean_state"] = state
        extra = [f'"{raw}" is also a US state ({STATE_NAMES[state]}); say so if the user meant the state.'] if state else []
        return ok(data, assumptions=[note, *extra], sources=[SOURCES["oa"]])
    if state:
        return ok({"kind": "state", "state": state, "states": [state], "ambiguous": False, "next_step": "Call rank_airports with this state."},
                  assumptions=[f'"{raw}" interpreted as the state {STATE_NAMES[state]} ({state}).'], sources=[SOURCES["oa"]])

    # 4. IATA code
    if re.fullmatch(r"[A-Za-z]{3}", raw):
        matches = _lookup([raw.upper()], "IATA code")
        if matches:
            return ok({"kind": "airport", "matches": matches, "ambiguous": False}, sources=[SOURCES["oa"]])

    # 5. Name / city search: every meaningful token must appear in "name city iata"
    tokens = [w for w in t.split(" ") if len(w) > 1 and w not in _STOP]
    if tokens:
        where = " AND ".join("lower(coalesce(r.name,'') || ' ' || coalesce(r.city,'') || ' ' || r.iata) LIKE ?" for _ in tokens)
        rows = query(f"""
            SELECT r.iata, r.name, r.city, r.state, m.ltm_pax
            FROM airports_ref r LEFT JOIN airport_metrics m USING (iata)
            WHERE {where} AND m.ltm_pax IS NOT NULL
            ORDER BY m.ltm_pax DESC LIMIT 5""", [f"%{w}%" for w in tokens])
        if rows:
            matches = [{**r, "why": "name/city match"} for r in rows]
            return ok({"kind": "fuzzy", "matches": matches, "ambiguous": len(matches) > 1},
                      assumptions=["Matched by name/city text, ordered by passenger volume. Confirm with the user if more than one is plausible."],
                      sources=[SOURCES["oa"]])

    return ok({"kind": "none", "matches": [], "ambiguous": False},
              caveats=[f'No US airport with scheduled passenger service matched "{raw}". Ask the user to clarify; do not guess a code.'])
