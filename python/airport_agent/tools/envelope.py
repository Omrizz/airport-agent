"""Every tool returns one envelope (port of src/tools/envelope.ts).

ok:  {ok, data, assumptions, caveats, data_as_of, sources}
err: {ok: false, error, hint?}
The agent is instructed to cite `data`, restate `assumptions` that matter and surface `caveats`.
Nothing numeric comes from the model.
"""
from __future__ import annotations

import math
from typing import Any

from ..data.db import data_as_of

SOURCES = {
    "t100": "BTS T-100 Segment (All Carriers), transtats.bts.gov",
    "otp": "BTS On-Time Performance (reporting carriers), transtats.bts.gov",
    "taf": "FAA Terminal Area Forecast, taf.faa.gov",
    "oa": "OurAirports, ourairports.com/data",
}


def ok(data: Any, assumptions: list[str] | None = None, caveats: list[str] | None = None,
       sources: list[str] | None = None) -> dict[str, Any]:
    return {"ok": True, "data": data, "assumptions": assumptions or [], "caveats": caveats or [],
            "data_as_of": data_as_of(), "sources": sources or []}


def err(error: str, hint: str | None = None) -> dict[str, Any]:
    return {"ok": False, "error": error, **({"hint": hint} if hint else {})}


def jround(x: float) -> int:
    """Round half up (JavaScript Math.round), so outputs match the TypeScript app exactly."""
    return math.floor(x + 0.5)


def _num(x: float) -> float | int:
    """Whole numbers as int, so JSON and f-strings print 85 rather than 85.0 (as JavaScript does)."""
    return int(x) if float(x).is_integer() else x


def r1(v: float | None) -> float | int | None:
    """One decimal. Keeps tool output compact and stops the model quoting 12 decimals."""
    return None if v is None else _num(jround(v * 10) / 10)


def pct1(v: float | None) -> float | int | None:
    """Fraction -> percent with one decimal."""
    return None if v is None else _num(jround(v * 1000) / 10)
