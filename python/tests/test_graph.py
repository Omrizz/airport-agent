"""The workflow end to end, with scripted models: real tools, real DuckDB, real graph edges."""
import json

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from airport_agent.agent.graph import DECLINE_TEXT, build_graph
from airport_agent.agent.router import Route

from .conftest import FakeRouter, tool_call


def router(intent="rank", places=None):
    return FakeRouter(lambda text: Route(intent=intent, places=places or []))


def run(graph, text, thread="t1"):
    return graph.invoke({"messages": [HumanMessage(text)]}, {"configurable": {"thread_id": thread}})


def test_out_of_scope_is_declined_without_calling_the_agent(scripted):
    model = scripted()  # no script: any agent call would fail the test
    g = build_graph(model=model, router_model=router("out_of_scope"))
    out = g.invoke({"messages": [HumanMessage("Should I buy Delta stock?")]})
    assert out["messages"][-1].text == DECLINE_TEXT and model.calls == []


def test_places_are_resolved_in_code_before_the_agent_runs(scripted):
    model = scripted(
        AIMessage("", tool_calls=[tool_call("compare_airports", {"airports": ["LAX", "SNA"]}, "c1")]),
        AIMessage("LAX and SNA compared."),
    )
    g = build_graph(model=model, router_model=router("compare", ["LA", "Santa Ana"]))
    out = g.invoke({"messages": [HumanMessage("Compare LA and Santa Ana congestion")]})
    # The model's first call already contains two completed resolve_airports results.
    first = model.calls[0]
    pre = [m for m in first if isinstance(m, ToolMessage)]
    assert [json.loads(m.text)["data"]["kind"] for m in pre] == ["metro", "metro"]
    assert json.loads(pre[0].text)["data"]["matches"][0]["iata"] == "LAX"
    assert out["intent"] == "compare" and out["grounding"]["untraced"] == []


def test_untraced_figure_triggers_one_revision_then_history_is_clean(scripted):
    model = scripted(
        AIMessage("", tool_calls=[tool_call("get_methodology", {}, "m1")]),
        AIMessage("The peer set is 999 airports."),  # 999 is not in any tool output
        AIMessage("The peer set needs at least 300,000 departing passengers a year."),
    )
    g = build_graph(model=model, router_model=router("methodology"), checkpointer=InMemorySaver())
    out = run(g, "How does scoring work?")
    assert out["revisions"] == 1 and out["grounding"]["untraced"] == []
    # The revision prompt named the figure...
    assert "999" in model.calls[2][-1].text
    # ...and neither the rejected draft nor the check's note stays in the conversation.
    texts = [m.text for m in out["messages"]]
    assert not any("999" in t for t in texts) and texts[-1].startswith("The peer set needs")


def test_revision_is_capped_and_report_is_kept(scripted):
    model = scripted(AIMessage("About 12345 flights."), AIMessage("Still 12345 flights."))
    g = build_graph(model=model, router_model=router("route_mix"))
    out = g.invoke({"messages": [HumanMessage("long haul?")]})
    assert out["revisions"] == 1 and out["grounding"]["untraced"] == ["12345"]
    assert out["messages"][-1].text == "Still 12345 flights."


def test_follow_up_sees_earlier_tool_results_via_checkpointer(scripted):
    model = scripted(
        AIMessage("", tool_calls=[tool_call("rank_airports", {"region": "New England", "top_n": 3}, "r1")]),
        AIMessage("BOS leads New England."),
        AIMessage("Because of scale."),
    )
    rt = router("rank", ["New England"])
    g = build_graph(model=model, router_model=rt, checkpointer=InMemorySaver())
    run(g, "Which New England airports are strong candidates?")
    rt.decide = lambda text: Route(intent="follow_up", places=[])
    out = run(g, "Why is BOS first?")
    sent = model.calls[-1]
    assert any(isinstance(m, ToolMessage) and m.name == "rank_airports" for m in sent)
    assert [m.type for m in out["messages"]][-2:] == ["human", "ai"]


def test_tool_errors_reach_the_model_as_envelopes(scripted):
    model = scripted(
        AIMessage("", tool_calls=[tool_call("route_mix", {"airport": "nope"}, "x1")]),
        AIMessage("That code is not valid."),
    )
    g = build_graph(model=model, router_model=router("route_mix"))
    g.invoke({"messages": [HumanMessage("long haul from nope?")]})
    err = json.loads([m for m in model.calls[1] if isinstance(m, ToolMessage)][-1].text)
    assert err["ok"] is False and "error" in err


def test_tool_call_limit_ends_with_a_plain_answer(scripted):
    from airport_agent.agent.graph import MAX_MODEL_CALLS, TOOL_LIMIT_TEXT
    model = scripted(*[AIMessage("", tool_calls=[tool_call("get_methodology", {}, f"m{i}")]) for i in range(MAX_MODEL_CALLS + 3)])
    g = build_graph(model=model, router_model=router("methodology"))
    out = g.invoke({"messages": [HumanMessage("loop forever")]})
    assert len(model.calls) == MAX_MODEL_CALLS
    assert out["messages"][-1].text == TOOL_LIMIT_TEXT and not out["messages"][-1].tool_calls


def test_ask_reports_one_turn(scripted):
    from airport_agent.agent.run import ask
    model = scripted(
        AIMessage("", tool_calls=[tool_call("get_methodology", {}, "m1")]),
        AIMessage("Four components, weighted 30/25/25/20."),
        AIMessage("Peer set needs 300,000 passengers."),
    )
    g = build_graph(model=model, router_model=router("methodology"), checkpointer=InMemorySaver())
    first = ask(g, "How does scoring work?", "th")
    second = ask(g, "And the peer set?", "th")
    assert [t["name"] for t in first["tools"]] == ["get_methodology"] and second["tools"] == []
    assert second["answer"].startswith("Peer set") and second["grounding"]["untraced"] == []
