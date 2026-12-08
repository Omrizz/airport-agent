"""The 8 tools as LangChain StructuredTools.

Each tool: pydantic-validated input -> plain Python function -> JSON envelope string.
A tool never raises into the agent loop: bad input, failures and oversize results become
{"ok": false, "error", "hint"} so the model can react (same contract as src/tools/index.ts).
"""
from __future__ import annotations

import json
from typing import Any, Callable

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, ValidationError

from .compare import CompareInput, compare_airports
from .demand_gap import DemandGapInput, demand_gap
from .envelope import err
from .estimate_upside import EstimateUpsideInput, estimate_upside
from .live_status import LiveStatusInput, live_status
from .methodology import MethodologyInput, methodology
from .rank import RankInput, rank_airports
from .resolve import ResolveInput, resolve_airports
from .route_mix import RouteMixInput, route_mix

MAX_RESULT_CHARS = 40_000

# name, description (what the model reads to pick a tool), input schema, implementation
SPECS: list[tuple[str, str, type[BaseModel], Callable[..., dict]]] = [
    ("resolve_airports",
     "Turn what the user typed (airport code, airport/city name, metro like 'LA' or 'Bay Area', US state, or region like 'New England') into airport codes or a list of states. Call this FIRST whenever the user names a place instead of a 3-letter code, and whenever a name could be ambiguous. If `ambiguous` is true, tell the user which airport(s) you assumed.",
     ResolveInput, lambda query: resolve_airports(query)),
    ("rank_airports",
     "Rank US airports by the deterministic Investment Opportunity Score (demand pressure, congestion, growth outlook, size of prize), nationally or within a region/state. Use for 'which airports are strong candidates for terminal expansion/renovation'. Returns scores, per-component and per-metric breakdown, flags, a sensitivity check, and airports in scope that were not scored. Optional `weights` re-weight the components if the user asks to emphasise something.",
     RankInput, rank_airports),
    ("compare_airports",
     "Compare 2-6 airports side by side on scale, demand (load factor, growth), and congestion (taxi-out, delays), with deterministic 'who is higher' contrasts and the score. Use for 'compare X and Y congestion/demand'. Resolve names to codes first.",
     CompareInput, compare_airports),
    ("route_mix",
     "Distance and service-type breakdown of departures from one airport: share of flights/passengers beyond a long-haul threshold (default 3,000 miles), distance bands, threshold sensitivity, passenger vs all-cargo mix, top long-haul destinations. Use for 'what percent of flights from X are long-haul' and similar route-length questions. The long-haul definition and passenger-vs-cargo scope MUST be stated in the answer.",
     RouteMixInput, route_mix),
    ("demand_gap",
     "Evidence about unmet or constrained demand at one airport: monthly load factors, months above a 'full' threshold, a seat-shortfall proxy, demand-vs-seat growth, ground congestion, and nearby alternatives that may absorb spill. Unmet demand is NOT directly measurable; this tool returns proxies and a list of what cannot be measured. Use for 'what is the unmet demand at X and why'.",
     DemandGapInput, demand_gap),
    ("estimate_upside",
     "Illustrative financial scenarios (optimistic, base, conservative) for one airport: added annual revenue and operating profit from the FAA-forecast passenger growth, an assumed build cost, simple payback and the breakeven build cost. Use when the user asks what an expansion could be worth in dollars or whether it could pay back. It rests on stated assumptions (national or peer revenue per passenger, two reference terminal projects), is NOT part of the investment score, and must be presented as an assumption-driven estimate with its caveats. The user's own assumptions can be passed in `custom`.",
     EstimateUpsideInput, estimate_upside),
    ("live_status",
     "Current FAA National Airspace System status (live API call) for 1-6 airports: active ground stops, ground delay programs, closures and general delays, with reasons. Use only when the user asks what is happening NOW or about current delays. It is a point-in-time reading, separate from the historical scores; never use it to compute or adjust a score.",
     LiveStatusInput, live_status),
    ("get_methodology",
     "Return the scoring method: peer set, components, metric weights, flags, and what is not modelled. Use when the user asks how scores work, why a weight is what it is, or what the limits are.",
     MethodologyInput, lambda: methodology()),
]


def run_tool(name: str, raw_input: dict[str, Any] | None) -> str:
    """Validate, run, serialise. Never raises."""
    spec = next((s for s in SPECS if s[0] == name), None)
    if spec is None:
        return json.dumps(err(f'Unknown tool "{name}".'))
    _, _, schema, fn = spec
    try:
        args = schema.model_validate(raw_input or {}).model_dump(exclude_none=True)
    except ValidationError as e:
        return json.dumps(err("Invalid input.", "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())))
    try:
        content = json.dumps(fn(**args), default=str)
    except Exception as e:  # noqa: BLE001 - a tool bug must reach the model as an error, not crash the turn
        return json.dumps(err(f"Tool failed: {e}"))
    if len(content) > MAX_RESULT_CHARS:
        return json.dumps(err("Result too large.", "Narrow the request (fewer airports or a smaller top_n)."))
    return content


def _make(name: str, description: str, schema: type[BaseModel]) -> StructuredTool:
    # Validation happens in run_tool, so the model always gets an error envelope, never a stack trace.
    def call(**kwargs: Any) -> str:
        return run_tool(name, kwargs)

    return StructuredTool.from_function(func=call, name=name, description=description, args_schema=schema,
                                        handle_validation_error=lambda e: json.dumps(err("Invalid input.", str(e))))


def langchain_tools() -> list[StructuredTool]:
    return [_make(n, d, s) for n, d, s, _ in SPECS]
