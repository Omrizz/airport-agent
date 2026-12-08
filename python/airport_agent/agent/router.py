"""Router: one small structured-output call that classifies the question and extracts the places it names.

The LLM only labels and extracts. What happens next is decided by graph edges (out_of_scope -> decline)
and by deterministic code (resolve node turns places into codes).
"""
from __future__ import annotations

from typing import Literal

from langchain_core.messages import AnyMessage, HumanMessage
from pydantic import BaseModel, Field

Intent = Literal["rank", "compare", "route_mix", "demand_gap", "upside", "live_status", "methodology", "follow_up", "out_of_scope"]


class Route(BaseModel):
    """How to handle the latest user message."""
    intent: Intent = Field(description=(
        "rank: which airports are strong candidates / rankings. compare: X vs Y. route_mix: long-haul share, route distances. "
        "demand_gap: unmet or constrained demand. upside: dollar value, payback, revenue of an expansion. live_status: what is happening right now, current delays. "
        "methodology: how the scoring works. follow_up: continues the earlier conversation (why, what if, re-weight, more detail). "
        "out_of_scope: clearly unrelated to US airports, air traffic or airport investment (stock tips, weather forecasts, coding help, other countries)."))
    places: list[str] = Field(default_factory=list, description="Places named in the latest message exactly as written: airport codes, airport names, cities, metros, states or regions (e.g. 'LA', 'Santa Ana', 'New England', 'SFO'). Empty if none.")


ROUTER_PROMPT = """You route questions for an assistant that screens US airports for terminal-investment potential using public aviation data.
Classify the LATEST user message and list the places it names. Earlier messages are context only: use them to recognise a follow-up.
When unsure whether something is in scope, do NOT choose out_of_scope; the main assistant handles borderline questions."""


def router_messages(history: list[AnyMessage], max_context: int = 6) -> list[AnyMessage]:
    """Latest user message plus a few earlier user/assistant texts (tool traffic is dropped to keep this call small)."""
    convo = [m for m in history if m.type in ("human", "ai") and m.text.strip()]
    context = convo[-(max_context + 1):-1]
    lines = "\n".join(f"{m.type}: {m.text[:500]}" for m in context)
    latest = convo[-1].text if convo else ""
    return [HumanMessage(f"{ROUTER_PROMPT}\n\nEarlier conversation:\n{lines or '(none)'}\n\nLatest user message:\n{latest}")]
