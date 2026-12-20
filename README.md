# Airport Investment Intelligence Agent

An AI agent that helps analysts screen US airports for terminal-expansion potential. It answers questions such as *"Which airports in New England are strong candidates for terminal expansion?"* or *"What is the unmet flight demand at SFO and why?"*, using public aviation data.

**How AI is used:** Claude picks tools, interprets questions, and explains results. **All numbers come from deterministic code** (scoring, ranking, shares, comparisons), and a grounding check flags any figure in an answer that does not trace back to tool output.

This repo has a TypeScript app (with a web UI) and a Python LangChain + LangGraph version of the same agent; see [Two versions](#two-versions-same-agent).

Design docs: **[Design overview](docs/DESIGN.md)** · [Scoring methodology](docs/SCORING.md) · [Financial scenarios](docs/FINANCE.md) · [Tool contract and agent](docs/TOOLS.md) · [Data check](DATA_CHECK.md)

## Two versions, same agent

The repo holds two implementations of the same agent. Pick either; both read the same committed data snapshot and need the same `ANTHROPIC_API_KEY`.

| | TypeScript app (repo root) | Python version ([`python/`](python/)) |
|---|---|---|
| Stack | Node 22+, Anthropic SDK, DuckDB | Python 3.11+, LangChain v1 + LangGraph, langchain-anthropic, DuckDB |
| Interfaces | Web chat UI (trace, score charts, voice), terminal chat, demo mode | Terminal chat, LangGraph Studio |
| Agent loop | Hand-rolled tool loop in `src/agent/agent.ts`, grounding check after the answer | Explicit `StateGraph`: router -> resolve -> agent (`create_agent`) -> grounding -> one bounded revise -> finalize |
| Docs | [docs/DESIGN.md](docs/DESIGN.md) | [python/DESIGN.md](python/DESIGN.md), [python/README.md](python/README.md) |

**What is the same:** the data, the scoring model and weights, the eight tools, the system prompt and the grounding rule (every figure in an answer must trace back to tool output). Parity is tested: `python/tests/test_parity.py` runs 28 tool calls and compares them with golden output from the TypeScript tools (`python/scripts/ts_golden.ts` regenerates it); they match exactly.

**What differs:** the control flow around the model. The TypeScript app lets the model drive one loop and checks grounding at the end. The Python version makes each decision a graph node owned by code: a small model (Haiku) first labels the question and declines out-of-scope ones before the main model is called, code resolves place names to airport codes, and if grounding finds untraced figures the draft goes back to the agent once with those figures to fix. Conversation memory is a LangGraph checkpointer keyed by thread id.

## Run the TypeScript app

First time? The two-page [run guide (PDF)](docs/RUN_GUIDE.pdf) walks through setup, demo mode and questions to try.

Requires Node 22+ (developed on Node 26). From the repo root:

```bash
npm install
cp .env.example .env        # then put your ANTHROPIC_API_KEY in .env
npm run web                 # chat UI at http://localhost:3000
```

On Windows (PowerShell or cmd) use `copy .env.example .env` instead of `cp`; the npm commands are the same.

Other commands:

| Command | What it does |
|---|---|
| `npm run chat` | Terminal chat |
| `npm run web:demo` | UI with **scripted** answers built from the real tools (no API key or credits needed; clearly labelled) |
| `npm run eval` | Runs the sample questions, follow-ups and a boundary probe against the live model and writes `docs/EVAL.md` (spends API tokens) |
| `npm test` | Vitest suite: scoring, tools against real data, agent loop (scripted fake model), server, markdown renderer |
| `npm run typecheck` | TypeScript type check |
| `npm run build-metrics` | Rebuilds `airport_metrics` from the downloaded data |
| `npm run live-sample` | Saves the live FAA NAS Status feed to `samples/` and lists airports with active programs (to capture a real fixture) |
| `npm run export-snapshot` | Writes the tables the agent reads to `snapshot/*.parquet` |

## Run the Python (LangChain + LangGraph) version

Requires Python 3.11+. Everything runs from the `python/` folder.

macOS / Linux:

```bash
cd python
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env               # then put your ANTHROPIC_API_KEY in .env

pytest                             # no API key needed
python -m airport_agent.cli        # chat in the terminal
python scripts/eval.py             # exam questions against the live model, writes python/docs/EVAL.md (spends API tokens)
```

Windows (PowerShell):

```powershell
cd python
python -m venv .venv               # if python is not on PATH: py -3.11 -m venv .venv  (or py -m venv .venv)
.venv\Scripts\activate             # cmd works too; in PowerShell, if scripts are blocked, run first:
                                   #   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
pip install -e ".[dev]"
copy .env.example .env             # then put your ANTHROPIC_API_KEY in .env

pytest
python -m airport_agent.cli
python scripts\eval.py
```

Once the venv is active, `python` and `pip` point at it, so the `py` launcher is only needed to create it.

The Python version loads `../snapshot/*.parquet` into an in-memory DuckDB on first use, so there is nothing to download.

**See the graph in LangGraph Studio** (optional): with the venv active, run `pip install -e ".[studio]"` and then `langgraph dev`. Studio opens in the browser and shows each node run, the state between nodes, and lets you replay steps.

**Tracing** (optional): add `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY` and `LANGSMITH_PROJECT` to `python/.env` to see every node, model call and tool call in LangSmith.

CI (`.github/workflows/python.yml`) runs `pytest` on Python 3.11 and 3.13 for every change under `python/` or `snapshot/`.

## Data

**Fresh clone: nothing to download.** The processed tables the agent reads are committed as `snapshot/*.parquet` (about 22 MB). On first use the app builds `data/airports.duckdb` from them automatically, so `npm install && npm run web:demo` works straight away. The Python version reads the same snapshot.

The raw source files (`data/`, about 600 MB) are not committed. To refresh the data from the public sources, rebuild them, then run `npm run export-snapshot` to update the committed snapshot:

1. `node scripts/download-t100.mjs 2024 2025 2026`, then unzip each into `data/t100/<year>/` (BTS T-100 segments, all carriers).
2. Download BTS On-Time Performance months from `transtats.bts.gov/PREZIP/` into `data/raw/`, unzip into `data/otp/<month>/`.
3. FAA TAF zip (`taf.faa.gov/Downloads/APO100_TAF_Final_2025.zip`): unzip into `data/taf/`, then `node scripts/xlsx-to-csv.mjs data/taf/Enplanements.xlsx data/taf/enplanements.csv`.
4. OurAirports `airports.csv` into `data/raw/`.
5. `npm run build-metrics`

See [DATA_CHECK.md](DATA_CHECK.md) for sources, quirks and checks.

## Layout
```
src/scoring/   deterministic score, percentile ranking, sensitivity
src/finance/   financial scenario assumptions and arithmetic (separate from the score)
src/tools/     eight tools the agent can call (zod-validated, uniform result envelope)
src/agent/     system prompt, tool loop, grounding check, cost estimate
src/data/      DuckDB access, region/window helpers, snapshot loader
src/server/    dependency-free HTTP + SSE server (localhost only)
web/           chat UI (vanilla JS): trace, score charts, voice in/out; welcome backdrop (decorative)
scripts/       data download/convert, metrics build, CLI chat, eval
snapshot/      committed parquet tables both versions read
python/        Python LangChain + LangGraph version (own README, DESIGN, tests)
```

## Welcome backdrop (decorative)

The landing screen shows particles flying the 160 busiest routes between the 60 busiest lower-48 airports (last 12 months of T-100, via `GET /api/backdrop`), spawned in proportion to passengers, with hub dots sized by traffic. It is decoration, not a chart: it has no axes or values, uses a fixed seed so every load looks the same, goes static under reduced-motion, is hidden on phones, and disappears once the first question is asked. It plays no part in scoring.

## Limits (read before trusting a ranking)
- Congestion uses 6 alternating months of on-time data (Jul, Sep, Nov 2025; Jan, Mar, May 2026), so all seasons are represented but not every month, and it covers large reporting carriers only.
- Scores screen for demand pressure; they do not model cost, returns, or whether the terminal is the binding constraint. Dollar figures come only from the separate `estimate_upside` scenarios (stated assumptions, not part of the score).
- "Unmet demand" is not directly measurable; the agent reports proxies.
