"""Helpers shared by the CLI and the eval: one turn in, answer + trace out."""
from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

# Approximate USD per million tokens (input, output, cache read), as in src/agent/cost.ts. Display only.
PRICES = {"claude-opus-5-5": (4, 20, 0.2), "claude-sonnet-5-5": (2, 10, 0.2), "claude-haiku-5-5": (0.1, 0.5, 0.01)}


def ask(graph: Any, text: str, thread_id: str) -> dict[str, Any]:
    """Run one user turn. Returns the answer, the tools called this turn, the route, grounding and token usage."""
    config = {"configurable": {"thread_id": thread_id}, "metadata": {"thread_id": thread_id}}  # thread_id groups turns in LangSmith
    before = len(graph.get_state(config).values.get("messages", [])) if getattr(graph, "checkpointer", None) else 0
    out = graph.invoke({"messages": [HumanMessage(text)]}, config)
    turn = out["messages"][before:]
    tools = [{"name": m.name, "ok": '"ok": false' not in m.text} for m in turn if isinstance(m, ToolMessage)]
    usage = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
    for m in turn:
        u = getattr(m, "usage_metadata", None) if isinstance(m, AIMessage) else None
        if u:
            d = u.get("input_token_details") or {}
            usage["cache_read"] += d.get("cache_read", 0) or 0
            usage["cache_write"] += d.get("cache_creation", 0) or 0
            usage["input"] += u.get("input_tokens", 0) - (d.get("cache_read", 0) or 0) - (d.get("cache_creation", 0) or 0)
            usage["output"] += u.get("output_tokens", 0)
    return {"answer": out["messages"][-1].text, "intent": out.get("intent"), "places": out.get("places", []),
            "tools": tools, "grounding": out.get("grounding", {}), "revisions": out.get("revisions", 0), "usage": usage}


def estimate_cost(model: str, usage: dict[str, int]) -> float | None:
    p = PRICES.get(model)
    if not p:
        return None
    i, o, cr = (x / 1e6 for x in p)
    return usage["input"] * i + usage["output"] * o + usage["cache_read"] * cr + usage["cache_write"] * i * 1.25
