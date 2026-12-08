"""rank_airports: the Investment Opportunity Score, nationally or in a region (port of rank.ts)."""
from __future__ import annotations

import re

from pydantic import BaseModel, Field

from ..data.db import all_metrics
from ..data.regions import STATE_NAMES, find_region, find_state
from ..scoring import COMPONENTS, DEFAULT_WEIGHTS, UNIVERSE, format_metric, in_universe, normalize_weights, score_airports, sensitivity
from ..scoring.score import js_round
from .envelope import SOURCES, err, ok, r1

class Weights(BaseModel):
    demand_pressure: float | None = Field(default=None, ge=0, le=1)
    congestion: float | None = Field(default=None, ge=0, le=1)
    growth: float | None = Field(default=None, ge=0, le=1)
    scale: float | None = Field(default=None, ge=0, le=1)

class RankInput(BaseModel):
    region: str | None = Field(default=None, description='Region, state, or comma-separated state codes to rank within, e.g. "New England", "CA", "MA,RI". Omit for the whole US.')
    top_n: int | None = Field(default=None, ge=1, le=25, description="How many airports to return (default 10).")
    weights: Weights | None = Field(default=None, description="Optional relative weights to override the defaults (they are re-normalised). Use when the user asks to emphasise something.")

def _states_for(region: str) -> tuple[list[str], str] | None:
    r = find_region(region)
    if r:
        return r["states"], re.sub(r"\b\w", lambda m: m.group().upper(), r["name"])
    parts = [p.strip() for p in re.split(r"[,;/]| and ", region, flags=re.I) if p.strip()]
    states = [find_state(p) for p in parts]
    if states and all(states):
        return states, ", ".join(states)  # type: ignore[arg-type]
    return None

def rank_airports(region: str | None = None, top_n: int | None = None, weights: dict | None = None) -> dict:
    metrics = all_metrics()
    flt = None
    scope = "United States (all)"
    states: list[str] | None = None
    if region:
        s = _states_for(region)
        if not s:
            return err(f'Could not interpret region "{region}".', "Call resolve_airports first, or pass state codes like MA,RI.")
        states, label = s
        flt = lambda m: (m.state or "") in states  # noqa: E731
        scope = f"{label} ({', '.join(states)})"

    w = {k: v for k, v in {**DEFAULT_WEIGHTS, **{k: v for k, v in (weights or {}).items() if v is not None}}.items()}
    if all(v == 0 for v in w.values()):
        return err("All weights are zero.", "Give at least one component a positive weight.")
    norm_w = normalize_weights(w)

    n = top_n or 10
    scored = score_airports(metrics, weights=w, filter=flt)
    if not scored:
        return ok({"scope": scope, "ranked": [], "note": "No airports in this scope pass the peer-set filter."},
                  caveats=[f"Peer set requires at least {UNIVERSE['min_ltm_pax']:,} departing passengers per year and {UNIVERSE['min_months_covered']} months of data."])

    top = [{
        "rank": s.rank, "national_rank": s.national_rank, "iata": s.iata, "name": s.name, "state": s.state,
        "score": r1(s.score), "confidence": s.confidence,
        "components": {c.id: {"score": r1(c.score), "weight_pct": r1(c.weight * 100), "points": r1(c.contribution)} for c in s.components},
        "metrics": {m.id: "n/a" if m.value is None else format_metric(m.unit, m.value) + ("" if m.percentile is None else f" (p{js_round(m.percentile)})")
                    for c in s.components for m in c.metrics},
        "strongest_signals": s.drivers,
        "flags": [f"[{f.code}] {f.message}" for f in s.flags],
    } for s in scored[:n]]

    # Airports in scope with passenger service that were NOT scored: say so, don't imply they scored low.
    not_scored_all = sorted((m for m in metrics if (not flt or flt(m)) and (m.ltm_pax or 0) > 0 and not in_universe(m)),
                            key=lambda m: -(m.ltm_pax or 0))
    not_scored = [{"iata": m.iata, "name": m.name, "state": m.state,
                   "ltm_passengers": None if m.ltm_pax is None else js_round(m.ltm_pax),
                   "reason": "below traffic floor" if (m.ltm_pax or 0) < UNIVERSE["min_ltm_pax"] else "incomplete history"}
                  for m in not_scored_all[:15]]

    sens = sensitivity(metrics, weights=w, filter=flt, k=min(5, len(scored)))
    flag_codes = {f[1:f.index("]")] for t in top for f in t["flags"]}
    shift = f"+/-{js_round(sens['delta'] * 100)}%"
    caveats = [
        *(["For some airports congestion rests on fewer than 6 months of on-time data, so it may reflect one season."] if "single_season_otp" in flag_codes else []),
        *(["For some airports, on-time data covers well under all departures (large carriers only)."] if "low_otp_coverage" in flag_codes else []),
        *(["Some airports carry a hand-written note that their binding constraint may not be the terminal; this does not change the score."] if "editorial_constraint" in flag_codes else []),
        "Taxi-out and delay are proxies for congestion, not measures of runway capacity.",
        "This screens where capacity would be absorbed; it does not estimate construction cost, returns, or whether the terminal is the bottleneck.",
        f"Top {sens['k']} is stable when each weight is shifted by {shift}." if sens["stable"]
        else f"Top {sens['k']} is NOT stable under {shift} weight changes; treat adjacent ranks as ties.",
    ]
    peer_size = len(score_airports(metrics))
    return ok({
        "scope": scope,
        "peer_set_size": peer_size,
        "scored_in_scope": len(scored),
        "weights_used_pct": {k: r1(v * 100) for k, v in norm_w.items()},
        "component_definitions": {c.id: c.label for c in COMPONENTS},
        "ranked": top,
        "sensitivity": {"top_k": sens["k"], "shift": shift, "stable": sens["stable"],
                        "rows": [{"iata": r["iata"], "base_rank": r["base_rank"], "rank_range": [r["min_rank"], r["max_rank"]],
                                  "share_in_top_k": r1(r["in_top_k_share"])} for r in sens["rows"]]},
        "not_scored_in_scope_total": len(not_scored_all),
        "not_scored_in_scope_listed": not_scored,
        "not_scored_note": f"{len(not_scored_all)} airports in scope have some passenger traffic but were not scored (most are very small or seasonal). Only the {len(not_scored)} largest are listed; quote the total, not the list length.",
    }, assumptions=[
        "Higher score = stronger case for added terminal capacity (demand pressure, congestion, growth, size of prize).",
        f"Percentiles are always national, among {peer_size} airports with at least {UNIVERSE['min_ltm_pax']:,} departing passengers/year; a regional ranking filters that national scoring afterwards.",
        f"Weights: {', '.join(f'{k} {js_round(v * 100)}%' for k, v in norm_w.items())}{' (user override)' if weights else ' (defaults)'}.",
        *([f"Region = {', '.join(STATE_NAMES[s] for s in states)}."] if states else []),
    ], caveats=caveats, sources=[SOURCES["t100"], SOURCES["otp"], SOURCES["taf"]])
