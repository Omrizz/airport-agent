"""Terminal chat: python -m airport_agent.cli  (needs ANTHROPIC_API_KEY)."""
from __future__ import annotations

import os
import uuid

from dotenv import load_dotenv
from langgraph.checkpoint.memory import InMemorySaver

from .agent.graph import build_graph


def main() -> None:
    load_dotenv()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit("ANTHROPIC_API_KEY is not set (copy .env.example to .env).")
    from .agent.run import ask

    graph = build_graph(checkpointer=InMemorySaver())
    thread = str(uuid.uuid4())
    print("Airport Investment Intelligence Agent (LangGraph). Ask about US airports; 'quit' to exit.\n")
    while True:
        try:
            q = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if q.lower() in {"quit", "exit"}:
            break
        if not q:
            continue
        r = ask(graph, q, thread)
        print(f"\n{r['answer']}\n")
        g = r["grounding"]
        tools = ", ".join(t["name"] for t in r["tools"]) or "none"
        print(f"  [route: {r['intent']} | places: {r['places'] or '-'} | tools: {tools} | "
              f"grounding: {g.get('traced', 0)}/{g.get('checked', 0)} traced{', untraced: ' + ', '.join(g['untraced']) if g.get('untraced') else ''}"
              f"{' | revised once' if r['revisions'] else ''}]\n")


if __name__ == "__main__":
    main()
