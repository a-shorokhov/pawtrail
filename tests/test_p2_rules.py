import pytest

from spikes.p2_rules import Query, Rule, cuts, fit, folds, metrics


def test_false_reports_and_extra_notifications_are_distinct() -> None:
    scores = [(0, 0.91), (1, 0.89), (2, 0.86), (3, 0.84)]
    rows = [Query("dog", 0, scores), Query("dog", None, scores)]
    assert metrics(rows, Rule(0.821)) == (1, 1, 5)
    assert metrics(rows, Rule(0.91)) == (0, 0, 0)
    assert Rule(0.9, dog=0.89).select(rows[0]) == [0]


def test_fallback_requires_real_runner_up_and_does_not_duplicate() -> None:
    rule = Rule(0.821, gap=0.20)
    assert rule.select(Query("cat", 1, [(1, 0.70)])) == []
    assert rule.select(Query("cat", 1, [(1, 0.70), (2, 0.35)])) == [1]
    assert rule.select(Query("cat", 1, [(1, 0.88), (2, 0.35)])) == [1]
    assert rule.select(Query("cat", 1, [(1, 0.70), (2, 0.70)])) == []


def test_grid_and_fit() -> None:
    assert cuts([0.821, 0.8215, -0.4]) == [1, 0.821, 0.820, -0.401]
    rows = [Query("dog", 0, [(0, 0.72)]), Query("cat", 1, [(1, 0.9)])]
    rows.extend([Query("cat", None, [(0, 0.8)])] * 2)
    assert metrics(rows, fit(rows, "shared")) == (1, 0, 0)
    assert metrics(rows, fit(rows, "species")) == (2, 0, 0)
    with pytest.raises(ValueError):
        folds(rows)
