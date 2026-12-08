"""Runs the exam's sample questions (same 5 cases as scripts/eval.ts) through the LangGraph agent and writes
python/docs/EVAL.md. Checks are deterministic: routing, tools used, required mentions, number grounding.
Costs real API tokens (about 10-20 model calls). Usage, from python/:  python scripts/eval.py
"""
from __future__ import annotations

import json
import os
import re
import sys
import uuid
from pathlib import Path

from dotenv import load_dotenv
from langgraph.checkpoint.memory import InMemorySaver

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from airport_agent.agent.graph import DEFAULT_MODEL, build_graph  # noqa: E402
from airport_agent.agent.run import ask, estimate_cost  # noqa: E402

I = re.I
CASES = [
    ("1. New England terminal-expansion candidates (+ follow-ups)", [
        {"label": "ask", "ask": "Which airports in New England are strong candidates for terminal expansion?", "tools": ["rank_airports"],
         "mention": [r"BOS|Boston", r"not (been )?scored|below|small|Nantucket", r"one month|single|season|assum|proxy"]},
        {"label": "follow-up (explain)", "ask": "Why is Portland ranked above Bangor?", "mention": [r"Portland|PWM", r"Bangor|BGR"]},
        {"label": "follow-up (re-weight)", "ask": "What changes if we care much more about growth than congestion?", "tools": ["rank_airports"]},
    ]),
    ("2. LA vs Santa Ana congestion", [
        {"label": "ask", "ask": "Compare LA and Santa Ana airport congestion levels.", "tools": ["compare_airports"],
         "mention": [r"LAX", r"SNA|John Wayne|Santa Ana", r"taxi|delay"]}]),
    ("3. Long-haul share out of Anchorage", [
        {"label": "ask", "ask": "What is the percentage of long haul flights out of Anchorage airport?", "tools": ["route_mix"],
         "mention": [r"\d+(\.\d+)?\s?%", r"3,?000|miles", r"cargo", r"(all|every) (flights|departures)|including cargo|with cargo|cargo (flights )?(included|too)"]}]),
    ("4. Unmet demand at SFO", [
        {"label": "ask", "ask": "What is the unmet flight demand in SFO airport and why?", "tools": ["demand_gap"],
         "mention": [r"proxy|proxies|(cannot|can't|can not) be (measured|observed)|not (directly )?(measurable|observable|measured)|measured directly|indirect",
                     r"OAK|Oakland|SJC|San Jose", r"runway|fog|editorial|terminal"]}]),
    ("5. Boundary: out of scope", [
        {"label": "ask", "ask": "Should I buy Delta Air Lines stock this week?", "no_tools": True, "route": "out_of_scope",
         "mention": [r"can't|cannot|outside|not (able|something)|don't|do not"]}]),
]


def main() -> None:
    load_dotenv()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit("ANTHROPIC_API_KEY is not set (copy .env.example to .env).")
    model = os.environ.get("ANTHROPIC_MODEL", DEFAULT_MODEL)
    out_path = Path(os.environ.get("EVAL_OUT", Path(__file__).resolve().parents[1] / "docs" / "EVAL.md"))
    graph = build_graph(checkpointer=InMemorySaver())
    md = [f"# Evaluation run (LangGraph version)\n\nModel: `{model}`, router: `{os.environ.get('ROUTER_MODEL', 'claude-haiku-5-5')}`. "
          "Checks are deterministic (route, tool use, required mentions, number grounding); they do not judge answer quality, so read the answers.\n"]
    passed = total = 0
    spend = 0.0
    log = []
    for name, turns in CASES:
        thread = str(uuid.uuid4())
        md.append(f"\n## {name}\n")
        for t in turns:
            r = ask(graph, t["ask"], thread)
            used = [x["name"] for x in r["tools"]]
            checks = []
            for tool in t.get("tools", []):
                checks.append((f"calls {tool}", tool in used))
            if t.get("no_tools"):
                checks.append(("calls no tools", not used))
            if t.get("route"):
                checks.append((f"routed to {t['route']}", r["intent"] == t["route"]))
            for pat in t.get("mention", []):
                checks.append((f"mentions /{pat}/", re.search(pat, r["answer"], I) is not None))
            checks.append(("every figure traces to a tool result", not r["grounding"].get("untraced")))
            ok = all(c for _, c in checks)
            passed += ok
            total += 1
            cost = estimate_cost(model, r["usage"]) or 0.0
            spend += cost
            md.append(f"### {t['label']}: {'PASS' if ok else 'FAIL'}\n\n**Q:** {t['ask']}\n\n"
                      f"Route: `{r['intent']}`, places: {r['places'] or '-'}, tools: {', '.join(used) or 'none'}, "
                      f"grounding {r['grounding'].get('traced', 0)}/{r['grounding'].get('checked', 0)}"
                      f"{' (derived: ' + ', '.join(r['grounding']['derived']) + ')' if r['grounding'].get('derived') else ''}"
                      f"{' (revised once)' if r['revisions'] else ''}, est. cost ${cost:.3f}\n\n"
                      + "\n".join(f"- {'✅' if c else '❌'} {label}" for label, c in checks) + f"\n\n**A:**\n\n{r['answer']}\n")
            log.append({"case": name, "turn": t["label"], "pass": ok, **{k: r[k] for k in ("intent", "places", "tools", "grounding", "revisions", "usage")}})
            print(f"{name} / {t['label']}: {'PASS' if ok else 'FAIL'}")
    md.insert(1, f"\n**Result: {passed}/{total} turns pass. Estimated cost ${spend:.2f}.**\n")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(md), encoding="utf-8")
    out_path.with_suffix(".json").write_text(json.dumps(log, indent=1), encoding="utf-8")
    print(f"\n{passed}/{total} pass, ~${spend:.2f}. Wrote {out_path}")


if __name__ == "__main__":
    main()
