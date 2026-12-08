"""US state names and the named regions an analyst might use. Deterministic, no LLM. Port of src/data/regions.ts."""
from __future__ import annotations

import re

STATE_NAMES: dict[str, str] = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming", "PR": "Puerto Rico", "VI": "U.S. Virgin Islands",
    "GU": "Guam",
}

NEW_ENGLAND = ["CT", "ME", "MA", "NH", "RI", "VT"]
MID_ATLANTIC = ["NJ", "NY", "PA"]
SOUTH_ATLANTIC = ["DE", "DC", "FL", "GA", "MD", "NC", "SC", "VA", "WV"]
EAST_SOUTH_CENTRAL = ["AL", "KY", "MS", "TN"]
WEST_SOUTH_CENTRAL = ["AR", "LA", "OK", "TX"]
EAST_NORTH_CENTRAL = ["IL", "IN", "MI", "OH", "WI"]
WEST_NORTH_CENTRAL = ["IA", "KS", "MN", "MO", "NE", "ND", "SD"]
MOUNTAIN = ["AZ", "CO", "ID", "MT", "NV", "NM", "UT", "WY"]
PACIFIC = ["AK", "CA", "HI", "OR", "WA"]

# US Census Bureau regions/divisions, plus a few common informal names: name -> (states, note)
REGIONS: dict[str, tuple[list[str], str | None]] = {
    "new england": (NEW_ENGLAND, None),
    "mid atlantic": (MID_ATLANTIC, None),
    "northeast": (NEW_ENGLAND + MID_ATLANTIC, "Census Northeast = New England + Mid-Atlantic"),
    "south atlantic": (SOUTH_ATLANTIC, None),
    "east south central": (EAST_SOUTH_CENTRAL, None),
    "west south central": (WEST_SOUTH_CENTRAL, None),
    "south": (SOUTH_ATLANTIC + EAST_SOUTH_CENTRAL + WEST_SOUTH_CENTRAL, "Census South"),
    "east north central": (EAST_NORTH_CENTRAL, None),
    "west north central": (WEST_NORTH_CENTRAL, None),
    "midwest": (EAST_NORTH_CENTRAL + WEST_NORTH_CENTRAL, "Census Midwest"),
    "mountain": (MOUNTAIN, None),
    "pacific": (PACIFIC, None),
    "west": (MOUNTAIN + PACIFIC, "Census West"),
    "pacific northwest": (["OR", "WA"], "Informal: Oregon and Washington only"),
    "southwest": (["AZ", "NM", "TX", "OK"], "Informal; definitions vary"),
    "great lakes": (["IL", "IN", "MI", "MN", "NY", "OH", "PA", "WI"], "Informal: Great Lakes states"),
    "gulf coast": (["AL", "FL", "LA", "MS", "TX"], "Informal: Gulf states"),
}


def norm(s: str) -> str:
    s = re.sub(r"[^a-z0-9 ]+", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


_NAME_TO_ABBR = {norm(name): abbr for abbr, name in STATE_NAMES.items()}


def find_region(text: str) -> dict | None:
    t = re.sub(r"^(the|in|around|near)\s+", "", norm(text))
    t = re.sub(r"\s+(region|area|states?)$", "", t)
    if t not in REGIONS:
        return None
    states, note = REGIONS[t]
    return {"name": t, "states": states, "note": note}


def find_state(text: str) -> str | None:
    t = re.sub(r"^(the|in|state of)\s+", "", norm(text))
    if t in _NAME_TO_ABBR:
        return _NAME_TO_ABBR[t]
    up = text.strip().upper()
    return up if up in STATE_NAMES else None


# Hand-written metro aliases: "LA", "Bay Area", "NYC". Primary airport first. Editorial, small, extendable.
METRO_ALIASES: dict[str, tuple[list[str], str]] = {
    "la": (["LAX", "BUR", "LGB", "ONT", "SNA"], "Los Angeles area. LAX is the primary airport; BUR, LGB, ONT and SNA are the nearby alternatives."),
    "los angeles": (["LAX", "BUR", "LGB", "ONT", "SNA"], "LAX is the primary airport; BUR, LGB, ONT and SNA are the nearby alternatives."),
    "santa ana": (["SNA"], "John Wayne Airport (Orange County)."),
    "john wayne": (["SNA"], "John Wayne Airport, Santa Ana (SNA)."),
    "orange county": (["SNA"], "John Wayne Airport (SNA) is the Orange County commercial airport."),
    "nyc": (["JFK", "LGA", "EWR"], "New York City area."),
    "new york": (["JFK", "LGA", "EWR"], "New York metro airports (EWR is in New Jersey)."),
    "bay area": (["SFO", "OAK", "SJC"], "San Francisco Bay Area."),
    "san francisco": (["SFO"], "SFO; Oakland (OAK) and San Jose (SJC) are the nearby alternatives."),
    "dc": (["DCA", "IAD", "BWI"], "Washington, DC area."),
    "washington": (["DCA", "IAD", "BWI"], "Washington, DC area (state of Washington is a different match: use 'Washington state')."),
    "chicago": (["ORD", "MDW"], "Chicago area."),
    "dallas": (["DFW", "DAL"], "Dallas area."),
    "houston": (["IAH", "HOU"], "Houston area."),
    "miami": (["MIA", "FLL"], "South Florida (FLL is Fort Lauderdale)."),
    "boston": (["BOS"], "Boston Logan; PVD, MHT and ORH are regional alternatives."),
}
