"""The LangGraph workflow.

    START -> router --(out_of_scope)--> decline -> END
               |
               v
            resolve  (deterministic: places -> airport codes / states, injected as resolve_airports results)
               |
               v
            agent    (LangChain create_agent: Claude + 8 deterministic tools + middleware)
               |
               v
           grounding (deterministic: does every figure trace to a tool result?)
               |--(untraced figures, first attempt)--> revise -> agent
               v
            finalize -> END

Conversation memory is the checkpointer (one thread_id per conversation), so follow-ups see earlier tool results.
"""
from __future__ import annotations

import os
import uuid
from typing import Annotated, Any, Literal, TypedDict

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, RemoveMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from ..tools.registry import langchain_tools, run_tool
from .grounding import check_grounding
from .prompt import SYSTEM_PROMPT
from .router import Route, router_messages

DEFAULT_MODEL = "claude-sonnet-5-5"  # chosen by measurement in the TS app (docs/MODEL_CHOICE.md)
DEFAULT_ROUTER_MODEL = "claude-haiku-5-5"  # a classification call: the small model is enough
MAX_REVISIONS = 1  # one grounding-driven rewrite; after that the answer goes out with its report
MAX_MODEL_CALLS = 9  # = 8 tool rounds + the final answer, as in the TS agent

DECLINE_TEXT = (
    "That's outside what I can help with. I screen US airports for terminal-investment potential using public "
    "aviation data (BTS T-100 and On-Time Performance, FAA forecasts), so I can't advise on that. I can rank airports "
    "in a region, compare airports on congestion and demand, break down route lengths (for example long-haul share), "
    "look at evidence of unmet demand, sketch illustrative expansion economics, or explain how the score works."
)

TOOL_LIMIT_TEXT = "I reached the limit on tool calls for one question before finishing. Please narrow the question and I will try again."


class State(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    intent: str
    places: list[str]
    grounding: dict[str, Any]
    revisions: int
    draft_ids: list[str]  # messages of a rejected draft, removed from history once the final answer is in


def _anthropic(model: str, **kw: Any) -> BaseChatModel:
    from langchain_anthropic import ChatAnthropic
    return ChatAnthropic(model=model, max_tokens=kw.pop("max_tokens", 16000), **kw)


def build_graph(model: BaseChatModel | None = None, router_model: BaseChatModel | None = None, checkpointer: Any = None):
    """Compile the workflow. Pass fake models in tests; pass a checkpointer for multi-turn chat."""
    middleware: list[Any] = [ModelCallLimitMiddleware(run_limit=MAX_MODEL_CALLS, exit_behavior="end")]
    if model is None:
        from langchain_anthropic.middleware import AnthropicPromptCachingMiddleware
        model = _anthropic(os.environ.get("ANTHROPIC_MODEL", DEFAULT_MODEL),
                           output_config={"effort": os.environ.get("ANTHROPIC_EFFORT", "medium")})
        middleware.insert(0, AnthropicPromptCachingMiddleware(ttl="5m"))
    if router_model is None:
        router_model = _anthropic(os.environ.get("ROUTER_MODEL", DEFAULT_ROUTER_MODEL), max_tokens=1024)

    agent = create_agent(model, tools=langchain_tools(), system_prompt=SYSTEM_PROMPT, middleware=middleware, name="analyst")
    classify = router_model.with_structured_output(Route)

    def router(state: State) -> dict:
        route: Route = classify.invoke(router_messages(state["messages"]))
        return {"intent": route.intent, "places": route.places, "revisions": 0, "draft_ids": [], "grounding": {}}

    def decline(state: State) -> dict:
        return {"messages": [AIMessage(DECLINE_TEXT)], "grounding": check_grounding(DECLINE_TEXT, []).as_dict()}

    def resolve(state: State) -> dict:
        """Resolve each named place with the same deterministic tool the agent has, and hand the results over
        as a completed resolve_airports call. The model sees them exactly as if it had called the tool."""
        places = list(dict.fromkeys(p.strip() for p in state.get("places", []) if p.strip()))[:4]
        if not places:
            return {}
        calls = [{"name": "resolve_airports", "args": {"query": p}, "id": f"pre_{uuid.uuid4().hex[:12]}"} for p in places]
        results = [ToolMessage(run_tool("resolve_airports", c["args"]), tool_call_id=c["id"], name="resolve_airports") for c in calls]
        return {"messages": [AIMessage(content="", tool_calls=calls), *results]}

    def grounding(state: State) -> dict:
        msgs = state["messages"]
        last = msgs[-1] if msgs else None
        if last is not None and last.type == "ai" and last.text.startswith("Model call limits exceeded"):
            # The call-limit middleware ended the run: replace its internal message (same id) with a plain answer.
            return {"messages": [AIMessage(TOOL_LIMIT_TEXT, id=last.id)], "grounding": check_grounding("", []).as_dict()}
        answer = last.text if last is not None and last.type == "ai" else ""
        outputs = [m.text for m in msgs if isinstance(m, ToolMessage)]  # whole conversation, so follow-ups can cite earlier results
        return {"grounding": check_grounding(answer, outputs).as_dict()}

    def after_grounding(state: State) -> Literal["revise", "finalize"]:
        return "revise" if state["grounding"]["untraced"] and state.get("revisions", 0) < MAX_REVISIONS else "finalize"

    def revise(state: State) -> dict:
        figures = ", ".join(state["grounding"]["untraced"])
        note = HumanMessage(
            f"[automatic grounding check] These figures in your answer do not appear in any tool result: {figures}. "
            "Rewrite the full answer for the user. For each figure: quote the tool's value instead, call a tool to get it, "
            "or, if it is simple arithmetic on tool values, keep it and say it is derived. Do not mention this check.",
            id=f"revise_{uuid.uuid4().hex[:12]}",
        )
        draft = state["messages"][-1]
        return {"messages": [note], "revisions": state.get("revisions", 0) + 1, "draft_ids": [*state.get("draft_ids", []), draft.id, note.id]}

    def finalize(state: State) -> dict:
        # Drop the rejected draft and the check's note, so the conversation history reads as one clean answer.
        return {"messages": [RemoveMessage(id=i) for i in state.get("draft_ids", []) if i]}

    g = StateGraph(State)
    g.add_node("router", router)
    g.add_node("decline", decline)
    g.add_node("resolve", resolve)
    g.add_node("agent", agent)
    g.add_node("grounding", grounding)
    g.add_node("revise", revise)
    g.add_node("finalize", finalize)
    g.add_edge(START, "router")
    g.add_conditional_edges("router", lambda s: "decline" if s["intent"] == "out_of_scope" else "resolve", ["decline", "resolve"])
    g.add_edge("decline", END)
    g.add_edge("resolve", "agent")
    g.add_edge("agent", "grounding")
    g.add_conditional_edges("grounding", after_grounding, ["revise", "finalize"])
    g.add_edge("revise", "agent")
    g.add_edge("finalize", END)
    return g.compile(checkpointer=checkpointer, name="airport_investment_agent")
