"""Parser test with a hand-written fixture (the TS app has the same limitation: no live sample with a program yet)."""
import json

from airport_agent.tools.live_status import live_status

FIXTURE = """<?xml version="1.0"?>
<AIRPORT_STATUS_INFORMATION><Update_Time>Mon Dec 8 13:00:00 2026 GMT</Update_Time>
 <Delay_type><Name>Ground Delay Programs</Name><Ground_Delay_List>
  <Ground_Delay><ARPT>SFO</ARPT><Reason>low ceilings</Reason><Avg>1 hour and 5 minutes</Avg><Max>2 hours</Max></Ground_Delay>
 </Ground_Delay_List></Delay_type>
 <Delay_type><Name>Ground Stop Programs</Name><Program_List>
  <Program><ARPT>EWR</ARPT><Reason>thunderstorms</Reason><End_Time>2:30 pm EST</End_Time></Program>
 </Program_List></Delay_type>
</AIRPORT_STATUS_INFORMATION>"""


def test_parses_programs_per_airport():
    r = live_status(["sfo", "EWR", "BOS"], fetch=lambda: FIXTURE)
    assert r["ok"] and r["data"]["faa_update_time"].startswith("Mon Dec 8")
    by = {x["airport"]: x for x in r["data"]["results"]}
    assert by["SFO"]["programs"] == [{"program": "Ground Delay Programs", "details": {"Reason": "low ceilings", "Avg": "1 hour and 5 minutes", "Max": "2 hours"}}]
    assert by["EWR"]["programs"][0]["program"] == "Ground Stop Programs"
    assert by["BOS"]["has_active_programs"] is False


def test_network_failure_is_an_error_envelope():
    def boom():
        raise TimeoutError("timed out")
    r = live_status(["SFO"], fetch=boom)
    assert r["ok"] is False and "hint" in r
    json.dumps(r)
