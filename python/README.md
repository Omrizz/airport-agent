# Airport Investment Intelligence Agent: Python + LangGraph version

A Python rebuild of the TypeScript agent in this repo, on **LangChain v1 + LangGraph**, with Claude as the model.
Same data snapshot, same scoring, same tools (outputs verified identical), but the flow around the model is an
explicit graph: router -> resolve -> agent -> grounding check (with one bounded revision). See [DESIGN.md](DESIGN.md).

## Run it
Requires Python 3.11+. From this `python/` folder:

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env               # then put your ANTHROPIC_API_KEY in .env

pytest                             # no API key needed
python -m airport_agent.cli        # chat in the terminal
python scripts/eval.py             # the 5 exam cases against the live model, writes docs/EVAL.md
```

The data comes from `../snapshot/*.parquet` (committed), loaded into an in-memory DuckDB on first use.

### See the graph in LangGraph Studio
```bash
pip install -e ".[studio]"
langgraph dev
```
This opens LangGraph Studio in the browser, where you can watch each node run, inspect state and replay steps.
The server reads `ANTHROPIC_API_KEY` from the repo-root `.env`. Studio lives at
https://smith.langchain.com/studio/?baseUrl=http://127.0.0.1:2024 (free LangSmith sign-in). Use Chrome or Edge;
Safari and Brave block the page from reaching localhost, so there run `langgraph dev --tunnel` and open the URL it prints.

### Tracing (optional)
Add `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY` and `LANGSMITH_PROJECT` to `.env`. Every node, model call and
tool call then shows up in LangSmith, grouped by conversation thread.

## Versions it was built against
langchain 1.5.2, langgraph 1.2.25, langchain-anthropic 1.9.0, duckdb 2.0.1, pydantic 2.14 (Python 3.13).
