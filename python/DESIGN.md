# Design: the LangGraph version

The same Airport Investment Intelligence Agent as the TypeScript app in this repo, rebuilt in Python on
LangChain v1 and LangGraph. The data, the scoring model, the tools and the system prompt are ported one to one.
What changes is the control flow around the model: it is now an explicit graph with code-owned decisions.

**In one paragraph.** A LangGraph `StateGraph` runs each question through five steps. A small model labels the
question and pulls out the places it names. Code resolves those places to airport codes. A LangChain
`create_agent` loop (Claude Sonnet plus 8 deterministic tools) answers. Code checks that every figure in the
answer appears in a tool result, and if one does not, the graph sends the draft back once with the figures to fix.
Out-of-scope questions are declined before the main model is ever called. Conversation memory is a LangGraph
checkpointer keyed by thread id.

## The graph

```mermaid
graph TD;
    START([start]) --> router
    router -.->|out_of_scope| decline
    router -.->|anything else| resolve
    resolve --> agent
    agent --> grounding
    grounding -.->|untraced figures, first try| revise
    revise --> agent
    grounding -.->|clean, or already revised| finalize
    decline --> END([end])
    finalize --> END
```
(Generated from the compiled graph with `graph.get_graph().draw_mermaid()`; `langgraph dev` shows it live in LangGraph Studio.)

| Node | LLM or code | What it does | Why it is a separate node |
|---|---|---|---|
| `router` | LLM (Haiku, structured output) | Labels the intent (rank, compare, route_mix, demand_gap, upside, live_status, methodology, follow_up, out_of_scope) and lists the places named | A cheap scope gate before the expensive model; intent is recorded on every run for tracing and evals |
| `decline` | Code | Fixed, polite out-of-scope answer listing what the agent can do | Refusals become deterministic and free; no tools can run |
| `resolve` | Code | Runs `resolve_airports` on each place and hands the results to the agent as a completed tool call | "LLM extracts, code decides": "LA" -> LAX (+ BUR, LGB, ONT, SNA), "New England" -> six states, always the same way |
| `agent` | LLM (Sonnet) + tools | `create_agent` with the 8 tools, prompt-caching and call-limit middleware | The part that genuinely needs reasoning: which tools, which arguments, how to explain |
| `grounding` | Code | Extracts every figure in the answer and checks it against all tool outputs in the conversation | The core guardrail, now able to change the flow instead of only reporting |
| `revise` | Code | Adds a note naming the untraced figures and loops back to `agent` (at most once) | A visible, bounded self-correction loop |
| `finalize` | Code | Removes the rejected draft and the note from history (`RemoveMessage`) | Follow-ups see one clean answer, not the correction |

### Where AI is used, and where it is not
Unchanged from the TypeScript design, with two more decisions moved into code:

| Claude does | Code does |
|---|---|
| Labels the question and extracts place names (router) | Decides what happens next from that label (graph edges) |
| Picks tools and arguments, chains them, writes the answer | Every score, rank, share, ratio and comparison (tools) |
| States assumptions and caveats in plain words | Resolving places to codes; region expansion |
| Rewrites an answer when told which figures failed | Finding figures that do not trace to a tool result, and deciding whether to retry |

## Why this shape

**Why LangGraph around the agent, not just `create_agent`.** The TypeScript agent is one loop: everything
(scope, resolution, the grounding check) happens inside the model's turn or after it. Here the business rules sit
in the graph, where they are visible, testable one node at a time, and traceable as separate spans. The LangChain
`langchain-build-agent` guidance puts it the same way: deterministic business routing belongs in workflow control,
agent-loop adaptations belong in middleware.

**Why `create_agent` inside, not hand-written tool nodes.** The tool loop itself is standard. `create_agent`
gives it with middleware hooks, so the two loop concerns are one line each: `ModelCallLimitMiddleware` (8 tool
rounds + 1 answer, as in the TS agent) and `AnthropicPromptCachingMiddleware` (the system prompt and tools are
static, so they are cached).

**Why not Deep Agents.** The LangChain skill recommends Deep Agents as the default starting point. Deep Agents
adds planning (a todo list), a virtual filesystem and subagents on top of `create_agent`. Our questions need one
to three deterministic tool calls each, the tools return compact JSON, and there is nothing to write to files or
delegate. Those features would add tokens, latency and failure modes without improving answers. The skill also
says a Deep Agent can be a node inside a LangGraph workflow, so if a future feature needs it (for example
"research one airport across many sources and write a memo"), it replaces the `agent` node without touching the
rest of the graph.

**Why the router uses a small model.** It is a classification call with a fixed schema. Haiku is enough and is
about 20x cheaper than Sonnet. The prompt tells it to prefer in-scope when unsure, because a wrong decline is
worse than an unnecessary agent call (the agent can still decline by itself, as the TS one does).

**Why the router does not restrict tools by intent.** Real questions often need two tools (resolve then compare;
rank then upside). Narrowing the toolset by a label would turn a router mistake into a wrong answer. Intent is
used for the scope gate, for tracing and for eval checks.

## What is new compared with the TypeScript agent

| | TypeScript | LangGraph version |
|---|---|---|
| Out-of-scope | Model decides inside its turn | Router gate; main model never called |
| Place resolution | Model is told to call `resolve_airports` first | Done in code before the agent runs, injected as a completed tool call |
| Grounding check | Reported to the UI | Reported **and** acted on: one rewrite naming the untraced figures |
| Memory | In-process message array, manual rollback on abort | Checkpointer per `thread_id` (in-memory here; Postgres/SQLite in production) |
| Tool-call limit, caching | Hand-written in the loop | Middleware |
| Observability | Custom SSE events | LangSmith tracing with no code (env vars); every node, model call and tool call is a span |
| Studio / visual debugging | n/a | `langgraph dev` opens the graph in LangGraph Studio |

## Parity with the TypeScript app
The scoring model (10 KPIs in 4 components, national percentiles, re-normalised weights for missing data,
confidence flags, +/-20% weight sensitivity) and all 8 tools were ported line by line. `tests/test_parity.py`
runs 28 tool calls (rankings with regions and custom weights, comparisons, route mixes, demand gaps, financial
scenarios, edge cases and errors) and requires the Python output to be **identical JSON** to the TypeScript
output on the same parquet snapshot. All 28 match. Small details mattered: JavaScript's `Math.round` rounds
half up while Python's `round` rounds half to even, so the port uses a `jround` helper; whole numbers are
emitted as integers so `85` does not become `85.0` in text the model reads.

SQL now uses bound parameters (`?`) for every user-supplied value instead of validated string interpolation.

## Tradeoffs and known limits
- **Extra call per turn.** The router adds one Haiku call (small cost, roughly a few hundred ms). Worth it for the
  scope gate and the explicit intent; it could be replaced with rules if latency mattered more.
- **Revisions cost a second answer.** The first live run (python/docs/EVAL.md) showed the TS-style check flagging
  honest arithmetic: "1.7 minutes longer (derived: 17.8 minus 16.1)". So the Python check now accepts a figure only
  when it is labelled derived (or "difference") on the same line **and** it is a sum, difference, ratio or percent
  change of figures the answer itself quotes from tools. Wrong arithmetic, or arithmetic without the label, is
  still flagged. In a markdown table row, a figure that is the arithmetic of two other figures in the same row
  ("| Growth | 20.0 | 12.2 | BGR ahead by 7.8 |") is also accepted, since models rarely label table cells. Dataset
  names such as "T-100" are no longer read as figures. The second live run passed 6/7; the one failure was exactly that table case. The loop stays capped at one rewrite.
- **Pre-resolution can over-resolve.** If the router extracts a place the question did not really need, the agent
  sees an extra resolve result. It is harmless (the model ignores it) but costs a few tokens.
- **Router mistakes.** A false `out_of_scope` would wrongly decline. Mitigated by the prompt and covered by the
  eval's boundary case; a production version would log declines for review.
- **Live status** is still tested only against a hand-written fixture, as in the TS app.

## Observability and evaluation
- Set `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` and every run is traced, grouped by `thread_id`.
- `scripts/eval.py` runs the same 5 exam cases as `scripts/eval.ts` with deterministic checks (route, tools used,
  required mentions, grounding) and writes `docs/EVAL.md`. A next step would be to load these cases into a
  LangSmith dataset and run them with `evaluate()` so results are compared across model or prompt changes.

## Testing
`pytest` runs 50+ tests with no API key: TS parity (28), the grounding-check cases ported from the TS suite,
scoring properties, the live-status parser, and the whole graph with scripted fake models (decline path,
pre-resolution, the revise loop and its cap, history cleanup, follow-ups through the checkpointer, tool
errors, the call limit).

## Code map
```
airport_agent/
  data/       db.py (DuckDB in memory over ../snapshot/*.parquet), regions.py
  scoring/    config.py (the model: weights, KPIs, peer set), score.py, sensitivity.py
  finance/    scenario assumptions and arithmetic (outside the score)
  tools/      one module per tool + envelope.py + registry.py (LangChain StructuredTools)
  agent/      graph.py (the StateGraph), router.py, grounding.py, prompt.py, run.py
  cli.py      terminal chat;  studio.py  entry point for langgraph dev
scripts/      eval.py, ts_golden.ts (regenerates the parity fixtures from the TS tools)
tests/        pytest suite
```
