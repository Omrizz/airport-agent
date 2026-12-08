"""live_status: FAA NAS Status feed, a point-in-time reading kept apart from the scores (port of liveStatus.ts).

The parser does not depend on the exact feed layout: any element with an <ARPT> child is a program
for that airport, named after the nearest <Name> above it.
"""
from __future__ import annotations

import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from .envelope import err, ok

NAS_URL = "https://nasstatus.faa.gov/api/airport-status-information"
TIMEOUT_S = 8


class LiveStatusInput(BaseModel):
    airports: list[Annotated[str, StringConstraints(pattern=r"^[A-Za-z]{3}$")]] = Field(min_length=1, max_length=6, description="IATA/FAA codes, e.g. ['SFO','OAK']")


def _clean(s: str | None) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def _leaves(el: ET.Element, out: dict[str, str]) -> dict[str, str]:
    for c in el:
        if len(c):
            _leaves(c, out)
        elif _clean(c.text):
            out[c.tag] = f"{out[c.tag]}; {_clean(c.text)}" if c.tag in out else _clean(c.text)
    return out


def all_programs(root: ET.Element) -> list[dict]:
    found: list[dict] = []

    def walk(n: ET.Element, program: str) -> None:
        name = next((c for c in n if c.tag.lower() == "name" and not len(c)), None)
        here = _clean(name.text) if name is not None and _clean(name.text) else program
        arpt = next((c for c in n if c.tag.upper() == "ARPT"), None)
        if arpt is not None and _clean(arpt.text):
            details: dict[str, str] = {}
            for c in n:
                if c is arpt:
                    continue
                if len(c):
                    _leaves(c, details)
                elif _clean(c.text):
                    details[c.tag] = f"{details[c.tag]}; {_clean(c.text)}" if c.tag in details else _clean(c.text)
            found.append({"airport": _clean(arpt.text).upper(), "program": here or n.tag.replace("_", " "), "details": details})
        for c in n:
            walk(c, here)

    walk(root, "")
    return found


def update_time(root: ET.Element) -> str | None:
    for el in root.iter():
        if re.search(r"update_?time", el.tag, re.I) and _clean(el.text):
            return _clean(el.text)
    return None


def parse_feed(xml: str, codes: list[str]) -> dict:
    root = ET.fromstring(xml)
    programs = all_programs(root)
    return {"faa_update_time": update_time(root),
            "results": [{"airport": c, "has_active_programs": any(p["airport"] == c for p in programs),
                         "programs": [{"program": p["program"], "details": p["details"]} for p in programs if p["airport"] == c]} for c in codes]}


def _fetch() -> str:
    req = urllib.request.Request(NAS_URL, headers={"accept": "application/xml,text/xml"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as res:  # noqa: S310 (fixed https URL)
        return res.read().decode("utf-8", "replace")


def live_status(airports: list[str], fetch=_fetch) -> dict:
    codes = list(dict.fromkeys(a.upper() for a in airports))
    try:
        xml = fetch()
    except Exception as e:  # network, HTTP or timeout
        return err(f"Could not reach FAA NAS Status: {e}", "Live status is unavailable right now; answer from the historical data and say so.")
    if not re.search(r"airport_status|delay|ground|closure", xml, re.I):
        return err("FAA NAS Status returned an unexpected response.", "Treat live status as unavailable.")
    try:
        parsed = parse_feed(xml, codes)
    except ET.ParseError:
        return err("FAA NAS Status returned XML that could not be parsed.", "Treat live status as unavailable.")
    return ok({"fetched_at": datetime.now(timezone.utc).isoformat(), **parsed}, assumptions=[
        "Live status is the FAA National Airspace System (NAS) feed at the moment of the call: ground stops, ground delay programs, closures and general delays.",
        "An airport with no entry has no active FAA program right now. That is not evidence about typical conditions.",
    ], caveats=[
        "A snapshot of right now. It must not be mixed into the historical scores or compared with 12-month averages.",
        "The feed lists FAA-declared programs only; it does not include every gate or terminal problem.",
    ], sources=["FAA NAS Status, nasstatus.faa.gov"])
