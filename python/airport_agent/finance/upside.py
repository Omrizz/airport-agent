"""Pure scenario arithmetic (port of src/finance/upside.ts). No I/O: same inputs, same numbers."""
from __future__ import annotations

from ..tools.envelope import jround


def _m(usd: float) -> float:
    """$ -> $ millions, 1 decimal. Money fields end in _usd_m; the grounding check relies on that suffix."""
    return jround(usd / 1e5) / 10


def _r2(v: float) -> float:
    return jround(v * 100) / 100


def compute_scenario(s: dict, added_enplanements: float, share_of_growth: float, horizon_years: int) -> dict:
    counted = added_enplanements * share_of_growth
    profit_per = s["revenue_per_enplanement"] - s["opex_per_enplanement"]
    profit = counted * profit_per
    capex = counted * s["capex_per_added_enplanement"]
    out = {
        "id": s["id"], "label": s["label"],
        "revenue_per_enplanement": _r2(s["revenue_per_enplanement"]),
        "opex_per_enplanement": _r2(s["opex_per_enplanement"]),
        "operating_profit_per_enplanement": _r2(profit_per),
        "operating_margin_pct": jround(profit_per / s["revenue_per_enplanement"] * 1000) / 10 if s["revenue_per_enplanement"] > 0 else 0,
        "capex_per_added_enplanement": jround(s["capex_per_added_enplanement"]),
        "added_enplanements_counted": jround(counted),
        "added_annual_revenue_usd_m": _m(counted * s["revenue_per_enplanement"]),
        "added_annual_operating_profit_usd_m": _m(profit),
        "capex_usd_m": _m(capex),
        # capex / added annual operating profit at the 2035 run rate; ignores ramp-up, discounting and inflation
        "simple_payback_years": jround(capex / profit * 10) / 10 if profit > 0 else None,
        # highest build cost per added annual enplanement that operating profit repays within the horizon
        "breakeven_capex_per_enplanement": jround(profit_per * horizon_years) if profit_per > 0 else None,
        "horizon_years": horizon_years,
    }
    if s.get("basis"):
        out["basis"] = s["basis"]
    return out
