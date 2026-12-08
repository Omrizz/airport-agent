from airport_agent.data.db import all_metrics
from airport_agent.scoring import COMPONENTS, normalize_weights, percentile_of, score_airports, sensitivity, weighted_mean


def test_percentile_mid_rank_ties():
    assert percentile_of([1, 2, 3, 4, 5], 1) == 0
    assert percentile_of([1, 2, 3, 4, 5], 5) == 100
    assert percentile_of([1, 2, 2, 4], 2) == 50  # tie block shares its middle
    assert percentile_of([7], 7) == 50


def test_weighted_mean_skips_missing():
    assert weighted_mean([(None, 1), (80, 1), (40, 3)]) == 50
    assert weighted_mean([(None, 1)]) is None


def test_weights_sum_to_one():
    assert abs(sum(c.weight for c in COMPONENTS) - 1) < 1e-9
    for c in COMPONENTS:
        assert abs(sum(m.weight for m in c.metrics) - 1) < 1e-9
    assert normalize_weights({"a": 2, "b": 2}) == {"a": 0.5, "b": 0.5}


def test_regional_rank_keeps_national_percentiles():
    national = {s.iata: s for s in score_airports(all_metrics())}
    ne = score_airports(all_metrics(), filter=lambda m: m.state in {"MA", "ME", "VT", "NH", "RI", "CT"})
    assert [s.rank for s in ne] == list(range(1, len(ne) + 1))
    for s in ne:
        assert s.score == national[s.iata].score and s.national_rank == national[s.iata].national_rank


def test_sensitivity_has_base_plus_two_per_component():
    rep = sensitivity(all_metrics(), k=5)
    assert rep["scenarios"] == 1 + 2 * len(COMPONENTS) and len(rep["rows"]) == 5
