"""Port of the grounding-check tests in tests/agent.test.ts."""
import json

from airport_agent.agent.grounding import check_grounding, extract_numbers, harvest_numbers

TOOL = json.dumps({"ok": True, "data": {"load_factor_pct": 82.3, "passengers": 26488386, "share": 0.178, "rows": [{"miles": 3000}]}})
MONEY = json.dumps({"ok": True, "data": {"scenarios": [
    {"added_annual_revenue_usd_m": 126.3, "added_annual_operating_profit_usd_m": 65.8, "capex_usd_m": 1431.4},
    {"added_annual_revenue_usd_m": 192.4, "capex_usd_m": 2862.2}]}})


def test_harvests_numeric_leaves_including_strings():
    nums = harvest_numbers([json.dumps({"a": 5, "b": "p88 and 1,234", "c": [7.5]})])
    assert {5, 88, 1234, 7.5} <= set(nums)


def test_extracts_figures_ignoring_years_and_tiny_integers():
    raw = [n[0] for n in extract_numbers("In 2026 SFO had 3 terminals and 26.5M passengers, 82.3% load factor, about 5x more.")]
    assert raw == ["26.5M", "82.3%"]


def test_traces_rounded_and_scaled_figures():
    r = check_grounding("SFO carried 26.5M passengers at an 82.3% load factor and 17.8% share beyond 3,000 miles.", [TOOL])
    assert r.untraced == [] and r.traced == r.checked


def test_traces_formatted_strings():
    t = json.dumps({"ok": True, "data": {"metrics": {"added": "5.6M (p93)", "pax": "26.5M (p96)", "small": "278k (p47)"}}})
    assert check_grounding("It adds 5.6M passengers by 2035 and carries 26.5M today; 278k at the smaller one.", [t]).untraced == []


def test_flags_invented_figure():
    assert check_grounding("The load factor was 91.7% and 26.5M people flew.", [TOOL]).untraced == ["91.7%"]


def test_dollar_millions_and_billions():
    r = check_grounding("It adds $126M of revenue and $66M of profit on a $1.43B build, or about $1.4B; the base case is $2.9B and $192M.", [MONEY])
    assert r.untraced == []


def test_flags_derived_dollars():
    assert check_grounding("Profit would be $131M, or $500M, over 43 years.", [MONEY]).untraced == ["131M", "500M", "43"]


def test_rounding_must_match():
    assert check_grounding("Revenue is $130M and the build costs $1.5B.", [MONEY]).untraced == ["130M", "1.5B"]


def test_whole_number_rounding():
    t = json.dumps({"ok": True, "data": {"simple_payback_years": 153.1, "other": 40}})
    assert check_grounding("Payback is 153 years.", [t]).untraced == []
    assert check_grounding("Payback is 150 years.", [t]).untraced == ["150"]


def test_only_usd_m_fields_are_scaled():
    t = json.dumps({"ok": True, "data": {"load_factor_pct": 82.3}})
    assert check_grounding("It was $82M.", [t]).untraced == ["82M"]


def test_dataset_names_are_not_figures():
    assert [n[0] for n in extract_numbers("Source: BTS T-100 and FAA Form-127.")] == []
    assert check_grounding("Data from T-100 [T-100].", []).untraced == []


def test_ranges_are_read_as_positive_numbers():
    assert [n[1] for n in extract_numbers("between 82.3-85.0% full")] == [82.3, 85.0]


def test_labelled_derived_arithmetic_is_accepted():
    t = json.dumps({"ok": True, "data": {"a_p90": 17.8, "b_p90": 16.1, "lf": 82.3, "lf2": 78.5}})
    r = check_grounding("P90 taxi-out is 17.8 vs 16.1 min, 1.7 min longer (derived). Load factor 82.3% vs 78.5%, a 3.8-point gap (derived).", [t])
    assert r.untraced == [] and r.derived == ["1.7", "3.8"]


def test_derived_label_does_not_excuse_wrong_arithmetic_or_unlabelled_figures():
    t = json.dumps({"ok": True, "data": {"a": 17.8, "b": 16.1}})
    assert check_grounding("17.8 vs 16.1, so 2.4 min longer (derived).", [t]).untraced == ["2.4"]
    assert check_grounding("17.8 vs 16.1, so 1.7 min longer.", [t]).untraced == ["1.7"]


def test_derived_can_build_on_derived():
    t = json.dumps({"ok": True, "data": {"g": [20.0, 12.2], "c": [20.9, 14.9]}})
    text = ("Growth: 7.8 more points for BGR (derived: 20.0 minus 12.2). Congestion: 6.0 more (derived: 20.9 minus 14.9).\n"
            "That is less than BGR's 13.8-point advantage (derived).")
    r = check_grounding(text, [t])
    assert r.untraced == [] and set(r.derived) == {"7.8", "13.8"}  # 6.0 is a small number, not checked


def test_table_row_differences_count_as_derived():
    t = json.dumps({"ok": True, "data": {"bgr": 20.0, "pwm": 12.2, "s1": 3.9, "s2": 9.4, "lf": 81.7, "w": [25, 20]}})
    table = ("| Component | BGR | PWM | Edge |\n|---|---|---|---|\n"
             "| Growth (25%) | 20.0 | 12.2 | BGR ahead by 7.8 |\n"
             "| Size of prize (20%) | 3.9 | 9.4 | PWM ahead by 5.5 |\n"
             "| Load factor | 81.7 | 12.2 | gap 13.3 |\n")
    r = check_grounding(table, [t])
    assert set(r.derived) == {"7.8", "5.5"} and r.untraced == ["13.3"]  # 13.3 is not 81.7 - 12.2
