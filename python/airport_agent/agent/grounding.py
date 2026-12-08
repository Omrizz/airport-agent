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
    # Figures labelled "derived" that are a difference, ratio or percent change of two traced figures in the
    # same answer. Counted as traced: the prompt allows simple arithmetic on tool values if it is labelled.
    derived: list[str] = field(default_factory=list)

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


def extract_numbers(answer: str) -> list[tuple[str, float, int, int]]:
    """(raw text, value, decimals shown, position) for each data-like figure in the answer."""
    found = []
    for m in _ANSWER_NUM.finditer(answer):
        num_str = m.group(1).replace(",", "")
        before = answer[max(0, m.start() - 2):m.start()]
        if re.search(r"[A-Za-z]-?$", before) and (num_str.startswith("-") or before.endswith("-")):
            continue  # part of a name such as "T-100" or "Form-127", not a figure
        before = before[-1:]
        if num_str.startswith("-") and before.isdigit():
            num_str = num_str[1:]  # a range such as "80-85%": the hyphen is not a minus sign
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
        found.append((m.group(0).strip(), value, decimals, m.start()))
    return found


_DERIVED = re.compile(r"\bderived\b|\bdifference\b|\bgap of\b", re.I)


def _labelled_derived(answer: str, pos: int, window: int = 80) -> bool:
    """True when the word "derived" (or "difference") sits in the same line, near the figure."""
    start = answer.rfind("\n", 0, pos) + 1
    end = answer.find("\n", pos)
    line = answer[max(start, pos - window): (len(answer) if end < 0 else end)][: 2 * window]
    return bool(_DERIVED.search(line))


def _table_row(answer: str, pos: int) -> str | None:
    """The markdown table row containing pos, or None."""
    start = answer.rfind("\n", 0, pos) + 1
    end = answer.find("\n", pos)
    line = answer[start:(len(answer) if end < 0 else end)].strip()
    return line if line.startswith("|") and line.endswith("|") else None


def _is_arithmetic(value: float, decimals: int, operands: list[float]) -> bool:
    """value is a + b, |a - b|, a / b or a percent change between two operands, within the rounding shown."""
    for i, a in enumerate(operands):
        for b in operands[i + 1:]:
            cands = [a + b, abs(a - b)]
            if a and b:
                cands += [a / b, b / a, abs(a - b) / abs(b) * 100, abs(a - b) / abs(a) * 100]
            if any(_close(value, c, decimals, None) for c in cands):
                return True
    return False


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
    misses: list[tuple[str, float, int, int]] = []
    traced_values: list[float] = []
    for raw, value, decimals, pos in nums:
        unit = UNIT[raw[-1].lower()] if raw[-1] in "kKmMbB" else None
        if any(_close(value, p, decimals, unit) or _close(value, p * 100, decimals, None) for p in pool):
            traced_values.append(value)
        else:
            misses.append((raw, value, decimals, pos))
    # Second pass: a labelled derived figure must be real arithmetic on figures the answer itself quotes.
    # Two passes, so a derived figure may build on an earlier derived one ("7.8 + 6.0 = 13.8 (derived)").
    # Operands: numbers written in the answer that trace to a tool value, plus small ones (<= 10), which the
    # check never verifies anyway. An invented operand above 10 is flagged on its own, so it cannot hide here.
    small = [float(x) for x in re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?![\d.])", answer, re.ASCII)
             if float(x) <= 10 or any(_close(float(x), p, len(x.split(".")[1]) if "." in x else 0, None) for p in pool)]
    operands = list(dict.fromkeys(traced_values + small))[:200]
    derived: list[str] = []
    for _ in range(2):
        for raw, value, decimals, pos in misses:
            if raw in derived or raw.endswith(("k", "K", "m", "M", "b", "B")) or not _labelled_derived(answer, pos):
                continue
            if _is_arithmetic(value, decimals, operands):
                derived.append(raw)
                operands.append(value)
    # Table rows: "| Growth | 20.0 | 12.2 | BGR ahead by 7.8 |". A figure that is the arithmetic of two other
    # figures in the SAME row (each traced, or small) is derived even without the label.
    for raw, value, decimals, pos in misses:
        if raw in derived or raw.endswith(("k", "K", "m", "M", "b", "B")):
            continue
        row = _table_row(answer, pos)
        if row is None:
            continue
        cells = [float(x) for x in re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?![\d.])", row, re.ASCII)]
        row_ops = [c for c in cells if c != value and c in operands]
        if _is_arithmetic(value, decimals, row_ops):
            derived.append(raw)
    untraced = [raw for raw, *_ in misses if raw not in derived]
    return GroundingReport(checked=len(nums), traced=len(nums) - len(untraced), untraced=list(dict.fromkeys(untraced)),
                           derived=list(dict.fromkeys(derived)))
