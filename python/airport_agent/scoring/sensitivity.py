"""Weight sensitivity (port of src/scoring/sensitivity.ts): does the top K survive +/-delta on each weight?"""
from __future__ import annotations

import math
from typing import Callable, Sequence

from ..data.db import AirportMetrics
from .config import COMPONENTS, DEFAULT_WEIGHTS
from .score import score_airports


def sensitivity(
    all_metrics: Sequence[AirportMetrics],
    weights: dict[str, float] | None = None,
    filter: Callable[[AirportMetrics], bool] | None = None,
    k: int = 5,
    delta: float = 0.2,
    stable_share: float = 0.75,
) -> dict:
    base_w = {**DEFAULT_WEIGHTS, **(weights or {})}
    variants = [base_w]
    for c in COMPONENTS:
        for factor in (1 - delta, 1 + delta):
            variants.append({**base_w, c.id: base_w[c.id] * factor})
    runs = [score_airports(all_metrics, weights=w, filter=filter) for w in variants]
    rows = []
    for b in runs[0][:k]:
        ranks = [next((x.rank for x in r if x.iata == b.iata), math.inf) for r in runs]
        rows.append({
            "iata": b.iata, "base_rank": b.rank, "min_rank": min(ranks), "max_rank": max(ranks),
            "in_top_k_share": sum(1 for r in ranks if r <= k) / len(ranks),
        })
    return {"k": k, "delta": delta, "scenarios": len(variants), "rows": rows,
            "stable": all(r["in_top_k_share"] >= stable_share for r in rows)}
