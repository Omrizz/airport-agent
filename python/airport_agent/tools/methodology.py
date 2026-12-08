"""get_methodology: the scoring method, straight from the config (port of methodology.ts)."""
from __future__ import annotations

from pydantic import BaseModel

from ..scoring import COMPONENTS, DEFAULT_WEIGHTS, UNIVERSE
from ..scoring.score import js_round
from .envelope import SOURCES, ok


class MethodologyInput(BaseModel):
    pass


def methodology() -> dict:
    return ok({
        "purpose": "Screening score for where extra terminal capacity would be absorbed by existing or forecast demand.",
        "peer_set": f"US airports with at least {UNIVERSE['min_ltm_pax']:,} departing passengers in the last 12 months and at least {UNIVERSE['min_months_covered']} months of data.",
        "method": "Each metric becomes a national percentile (0-100). A component score is the weighted mean of its metric percentiles; the total is the weighted mean of component scores. Missing metrics are dropped and weights re-normalised, never counted as zero.",
        "components": [{
            "id": c.id, "label": c.label, "default_weight_pct": js_round(DEFAULT_WEIGHTS[c.id] * 100),
            "metrics": [{"id": m.id, "label": m.label, "weight_in_component_pct": js_round(m.weight * 100)} for m in c.metrics],
        } for c in COMPONENTS],
        "flags": {
            "single_season_otp": "Congestion based on fewer than 6 months of on-time data.",
            "low_otp_coverage": "On-time data covers under 60% of departures.",
            "short_history": "Fewer than 12 months of passenger data.",
            "missing_component": "A whole component has no data; the score is re-weighted.",
            "editorial_constraint": "Hand-written note (not data-derived) that the terminal may not be the binding constraint.",
        },
        "confidence": "high = no issues, medium = one, low = two or more.",
        "sensitivity": "Rankings are re-run with each component weight scaled by 0.8 and 1.2 to show whether the top airports hold.",
        "financial_layer": "Separate from the score: the estimate_upside tool gives illustrative revenue, operating profit, build cost and payback scenarios from stated assumptions. It is not part of the score and does not change any ranking.",
        "not_modelled": ["Airport-specific construction cost or financial return (only generic, stated scenarios exist, outside the score)", "Runway, airspace or gate capacity", "Local politics, land, environmental limits", "Fares and yield"],
    }, sources=[SOURCES["t100"], SOURCES["otp"], SOURCES["taf"]])
