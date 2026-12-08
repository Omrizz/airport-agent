"""Percentile scoring (port of src/scoring/score.ts and rank.ts). Pure functions, no I/O."""
from __future__ import annotations

import bisect
import math
from dataclasses import dataclass, field
from typing import Callable, Iterable, Sequence

from ..data.db import AirportMetrics
from .config import COMPONENTS, DEFAULT_WEIGHTS, EDITORIAL_CONSTRAINTS, LOW_OTP_COVERAGE, MIN_OTP_MONTHS, UNIVERSE, ComponentSpec


def js_round(x: float) -> int:
    """Round half up, like JavaScript Math.round (Python's round() is banker's rounding)."""
    return math.floor(x + 0.5)


def percentile_of(sorted_vals: Sequence[float], value: float) -> float:
    """Mid-rank percentile (0..100) of value within sorted_vals. Ties share the middle of their block."""
    n = len(sorted_vals)
    if n == 0:
        return math.nan
    if n == 1:
        return 50.0
    below = bisect.bisect_left(sorted_vals, value)
    equal = bisect.bisect_right(sorted_vals, value) - below
    return 100 * (below + (equal - 1) / 2) / (n - 1)


def weighted_mean(items: Iterable[tuple[float | None, float]]) -> float | None:
    """Weighted mean over entries that have a value, re-normalising weights. None if nothing is available."""
    s = w = 0.0
    for value, weight in items:
        if value is None or math.isnan(value) or weight <= 0:
            continue
        s += value * weight
        w += weight
    return None if w == 0 else s / w


def normalize_weights(weights: dict[str, float]) -> dict[str, float]:
    total = sum(max(0.0, v) for v in weights.values())
    if total <= 0:
        raise ValueError("weights must have a positive total")
    return {k: max(0.0, v) / total for k, v in weights.items()}


def in_universe(m: AirportMetrics) -> bool:
    return (m.ltm_pax or 0) >= UNIVERSE["min_ltm_pax"] and (m.months_covered or 0) >= UNIVERSE["min_months_covered"]


def _js_fixed(v: float, d: int) -> str:
    return f"{v:.{d}f}"


def format_metric(unit: str, v: float) -> str:
    if unit == "pct":
        return f"{_js_fixed(v * 100, 1)}%"
    if unit == "min":
        return f"{_js_fixed(v, 1)} min"
    if unit == "count":
        if v >= 1e6:
            return f"{_js_fixed(v / 1e6, 1)}M"
        return f"{js_round(v / 1e3)}k" if v >= 1e3 else str(js_round(v))
    return _js_fixed(v, 2)


def _ordinal(p: float) -> str:
    n = js_round(p)
    v = n % 100
    suffix = ["th", "st", "nd", "rd"]
    idx = (v - 20) % 10 if v >= 20 else v  # mirrors the TS lookup: suffix[(v-20)%10] ?? suffix[v] ?? "th"
    s = suffix[idx] if 0 <= idx < 4 and (v >= 20 or v < 4) else "th"
    return f"{n}{s} percentile"


@dataclass
class MetricResult:
    id: str
    label: str
    unit: str
    value: float | None
    percentile: float | None


@dataclass
class ComponentResult:
    id: str
    label: str
    score: float | None
    weight: float = 0.0  # normalised, after dropping unavailable components
    contribution: float = 0.0  # points added to the total
    metrics: list[MetricResult] = field(default_factory=list)


@dataclass
class Flag:
    code: str
    message: str


@dataclass
class ScoredAirport:
    iata: str
    name: str | None
    city: str | None
    state: str | None
    score: float
    rank: int
    national_rank: int  # percentiles are always national
    confidence: str
    components: list[ComponentResult]
    drivers: list[str]
    flags: list[Flag]
    metrics: AirportMetrics


def score_airports(
    all_metrics: Sequence[AirportMetrics],
    weights: dict[str, float] | None = None,
    filter: Callable[[AirportMetrics], bool] | None = None,
    components: Sequence[ComponentSpec] = COMPONENTS,
) -> list[ScoredAirport]:
    """Score the national peer set, rank it, then (optionally) filter and re-rank locally."""
    peers = [m for m in all_metrics if in_universe(m)]
    if not peers:
        return []
    comp_w = normalize_weights({c.id: (weights or {}).get(c.id, DEFAULT_WEIGHTS.get(c.id, c.weight)) for c in components})

    # 1. Sorted value arrays per metric -> percentile lookups.
    sorted_by_metric: dict[str, list[float]] = {}
    for c in components:
        for spec in c.metrics:
            vals = [v for v in (spec.value(p) for p in peers) if v is not None and math.isfinite(v)]
            sorted_by_metric[spec.id] = sorted(vals)

    # 2. Score every peer.
    scored: list[ScoredAirport] = []
    for m in peers:
        comps: list[ComponentResult] = []
        for c in components:
            mrs = []
            for spec in c.metrics:
                raw = spec.value(m)
                value = raw if raw is not None and math.isfinite(raw) else None
                srt = sorted_by_metric[spec.id]
                pct = None if value is None or len(srt) < 2 else percentile_of(srt, value)
                mrs.append(MetricResult(spec.id, spec.label, spec.unit, value, pct))
            score = weighted_mean((r.percentile, s.weight) for r, s in zip(mrs, c.metrics))
            comps.append(ComponentResult(c.id, c.label, score, metrics=mrs))
        # Re-normalise weights across components this airport actually has.
        w_total = sum(comp_w[r.id] for r in comps if r.score is not None)
        total = 0.0
        for r in comps:
            if r.score is None or w_total == 0:
                continue
            r.weight = comp_w[r.id] / w_total
            r.contribution = r.score * r.weight
            total += r.contribution
        flags = _build_flags(m, comps)
        issues = sum(1 for f in flags if f.code != "editorial_constraint")
        scored.append(ScoredAirport(
            iata=m.iata, name=m.name, city=m.city, state=m.state, score=total, rank=0, national_rank=0,
            confidence="high" if issues == 0 else "medium" if issues == 1 else "low",
            components=comps, drivers=_build_drivers(components, comps), flags=flags, metrics=m,
        ))

    # 3. National ranking (ties broken by IATA for determinism), then optional filter + local ranking.
    scored.sort(key=lambda s: (-s.score, s.iata))
    for i, s in enumerate(scored):
        s.national_rank = i + 1
    kept = [s for s in scored if filter(s.metrics)] if filter else scored
    for i, s in enumerate(kept):
        s.rank = i + 1
    return kept


def _build_flags(m: AirportMetrics, comps: list[ComponentResult]) -> list[Flag]:
    flags: list[Flag] = []
    if (m.months_covered or 0) < 12:
        flags.append(Flag("short_history", f"Only {int(m.months_covered or 0)} of the last 12 months of T-100 data."))
    if m.otp_coverage is not None and m.otp_coverage < LOW_OTP_COVERAGE:
        flags.append(Flag("low_otp_coverage", f"On-time data covers only {m.otp_coverage * 100:.0f}% of departures (large carriers only); congestion may be understated or skewed."))
    if (m.otp_months or 0) < MIN_OTP_MONTHS:
        flags.append(Flag("single_season_otp", f"Congestion is based on {int(m.otp_months or 0)} month(s) of on-time data, so it may reflect one season."))
    missing = [c.label for c in comps if c.score is None]
    if missing:
        flags.append(Flag("missing_component", f"No data for: {', '.join(missing)}; score re-weighted over the rest."))
    if m.iata in EDITORIAL_CONSTRAINTS:
        flags.append(Flag("editorial_constraint", f"Editorial note (not data-derived): {EDITORIAL_CONSTRAINTS[m.iata]}"))
    return flags


def _build_drivers(components: Sequence[ComponentSpec], results: list[ComponentResult]) -> list[str]:
    rows: list[tuple[str, float]] = []
    for spec, r in zip(components, results):
        for ms, mr in zip(spec.metrics, r.metrics):
            if mr.percentile is None or mr.value is None:
                continue
            importance = r.weight * ms.weight  # contribution-weighted distance above the median
            rows.append((f"{mr.label}: {format_metric(mr.unit, mr.value)} ({_ordinal(mr.percentile)})", (mr.percentile - 50) * importance))
    rows = sorted((r for r in rows if r[1] > 0), key=lambda r: -r[1])
    return [t for t, _ in rows[:3]]
