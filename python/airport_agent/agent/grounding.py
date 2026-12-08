"""Deterministic check that numbers in an answer trace back to tool output (port of src/agent/grounding.ts).

It does not judge whether the answer is correct; it flags figures the model may have invented or computed.
Derived numbers (ratios, differences) show up as "untraced" by design: the prompt asks the model to label them.
In the LangGraph version this report also drives a conditional edge: untraced figures send the draft back once.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Iterable

UNIT = {"k": 1e3, "m": 1e6, "b": 1e9}
# Field-name convention for money: *_usd_m is US$ millions, *_usd_b US$ billions; their real value joins the pool.
KEY_SCALE = [(re.compile(r"_usd_m$"), 1e6), (re.compile(r"_usd_b$"), 1e9)]
_STR_NUM = re.compile(r"(-?\d[\d,]*\.?\d*)\s?([kKmMbB])?(?!\w)", re.ASCII)
_ANSWER_NUM = re.compile(r"(?<![\w.])(-?\d[\d,]*(?:\.\d+)?)\s?(%|[kKmMbB]\b|x\b)?", re.ASCII)


@dataclass
class GroundingReport:
    checked: int = 0
    traced: int = 0
    untraced: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def harvest_numbers(texts: Iterable[str]) -> list[float]:
    """All numeric leaves in the tool outputs, plus their unit-scaled forms."""
    out: list[float] = []

    def walk(v: Any, key: str = "") -> None:
        if isinstance(v, bool):
            return
        if isinstance(v, (int, float)):
            if math.isfinite(v):
                out.append(float(v))
                out.extend(v * mult for rx, mult in KEY_SCALE if rx.search(key))
        elif isinstance(v, str):
            # Tool strings like "5.6M (p93)": keep the plain number and also its scaled value.
            for m in _STR_NUM.finditer(v):
                try:
                    n = float(m.group(1).replace(",", ""))
                except ValueError:
                    continue
                out.append(n)
                if m.group(2):
                    out.append(n * UNIT[m.group(2).lower()])
        elif isinstance(v, list):
            for x in v:
                walk(x, key)
        elif isinstance(v, dict):
            for k, x in v.items():
                walk(x, k)

    for t in texts:
        try:
            walk(json.loads(t))
        except (ValueError, TypeError):
            pass  # non-JSON tool output: ignore
    return [n for n in out if math.isfinite(n)]


def extract_numbers(answer: str) -> list[tuple[str, float, int]]:
    """(raw text, value, decimals shown) for each data-like figure in the answer."""
    found = []
    for m in _ANSWER_NUM.finditer(answer):
        num_str = m.group(1).replace(",", "")
        try:
            value = float(num_str)
        except ValueError:
            continue
        suffix = (m.group(2) or "").lower()
        if suffix == "x":
            continue  # multipliers are derived by definition
        if suffix in UNIT:
            value *= UNIT[suffix]
        decimals = len(num_str.split(".")[1]) if "." in num_str else 0
        # Ignore things that are not data figures: years, ranks/small counts, bullet numbering.
        is_int = value.is_integer()
        if is_int and 1990 <= value <= 2060 and not suffix:
            continue
        if is_int and abs(value) <= 10 and not suffix:
            continue
        found.append((m.group(0).strip(), value, decimals))
    return found


def _close(a: float, b: float, decimals: int, mult: float | None) -> bool:
    if a == b:
        return True
    if mult:
        # "21.1M" vs 21,143,295: within the rounding of the digits shown, or within 0.6%.
        return abs(a - b) <= 0.5 * 10 ** -decimals * mult * (1 + 1e-9) or abs(a - b) / max(abs(b), 1) <= 0.006
    base = 0.5 * 10 ** -decimals + 1e-9  # rounding to the digits shown ("153" covers 152.5-153.5)
    tol = max(base, base * abs(b) * 0.001) if decimals == 0 and abs(b) > 100 else base
    return abs(a - b) <= tol


def check_grounding(answer: str, tool_outputs: Iterable[str]) -> GroundingReport:
    pool = harvest_numbers(tool_outputs)
    nums = extract_numbers(answer)
    untraced: list[str] = []
    for raw, value, decimals in nums:
        unit = UNIT[raw[-1].lower()] if raw[-1] in "kKmMbB" else None
        hit = any(_close(value, p, decimals, unit) or _close(value, p * 100, decimals, None) for p in pool)
        if not hit:
            untraced.append(raw)
    return GroundingReport(checked=len(nums), traced=len(nums) - len(untraced), untraced=list(dict.fromkeys(untraced)))
