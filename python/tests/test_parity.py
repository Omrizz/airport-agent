"""The Python tools must return exactly what the TypeScript tools return on the same snapshot.

Golden outputs come from the TS app (python/scripts/ts_golden.ts). Any drift in scoring, rounding, SQL or
wording fails here, so the two implementations can be trusted to give the same answers.
"""
import json
from pathlib import Path

import pytest

from airport_agent.tools.registry import run_tool

GOLDEN = json.loads((Path(__file__).parent / "golden" / "ts_tool_outputs.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", GOLDEN, ids=[f"{c['name']}-{json.dumps(c['input'], sort_keys=True)}" for c in GOLDEN])
def test_tool_output_matches_typescript(case):
    assert json.loads(run_tool(case["name"], case["input"])) == case["output"]
