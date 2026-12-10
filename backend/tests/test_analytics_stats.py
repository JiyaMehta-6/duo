"""Statistics helpers: percentiles, summaries, growth and moving windows.

These are the pure functions every later module will reuse (forecasting,
anomaly detection, dashboards), so their edge cases are pinned here without
any database in the way.
"""

from __future__ import annotations

import pytest

from app.services.analytics.stats import (
    change,
    describe,
    growth_rate,
    moving_average,
    percentile,
)

# --------------------------------------------------------------- percentile


def test_percentile_of_empty_is_none() -> None:
    assert percentile([], 50) is None


def test_percentile_of_single_value_is_that_value() -> None:
    assert percentile([7.0], 90) == 7.0


def test_percentile_interpolates_between_ranks() -> None:
    # [1, 2, 3, 4]: p50 lands between the 2nd and 3rd value, p90 near the top.
    assert percentile([1.0, 2.0, 3.0, 4.0], 50) == pytest.approx(2.5)
    assert percentile([1.0, 2.0, 3.0, 4.0], 90) == pytest.approx(3.7)


def test_percentile_is_order_independent_and_clamped() -> None:
    values = [4.0, 1.0, 3.0, 2.0]
    assert percentile(values, 100) == 4.0
    assert percentile(values, 0) == 1.0
    assert percentile(values, 50) == percentile(sorted(values), 50)


# ----------------------------------------------------------------- describe


def test_describe_of_empty_reports_nothing_rather_than_raising() -> None:
    stats = describe([])
    assert stats["count"] == 0
    assert stats["min"] is None
    assert stats["mean"] is None
    assert stats["stddev"] is None


def test_describe_computes_the_full_summary() -> None:
    stats = describe([2.0, 4.0, 6.0, 8.0])
    assert stats["count"] == 4
    assert stats["min"] == 2.0
    assert stats["max"] == 8.0
    assert stats["mean"] == 5.0
    assert stats["median"] == 5.0
    assert stats["p90"] == pytest.approx(7.4)
    assert stats["stddev"] == pytest.approx(2.5819, abs=1e-4)


def test_describe_single_value_has_no_stddev() -> None:
    stats = describe([42.0])
    assert stats["count"] == 1
    assert stats["mean"] == 42.0
    assert stats["stddev"] is None


# ------------------------------------------------------ change / growth rate


def test_change_is_the_absolute_difference() -> None:
    assert change(150.0, 100.0) == 50.0
    assert change(100.0, 150.0) == -50.0


def test_change_with_a_missing_side_is_none() -> None:
    assert change(150.0, None) is None
    assert change(None, 100.0) is None


def test_growth_rate_is_relative_to_the_previous_value() -> None:
    assert growth_rate(150.0, 100.0) == pytest.approx(0.5)
    assert growth_rate(50.0, 100.0) == pytest.approx(-0.5)


def test_growth_rate_with_zero_previous_is_none_not_infinite() -> None:
    assert growth_rate(150.0, 0.0) is None
    assert growth_rate(0.0, 0.0) is None
    assert growth_rate(150.0, None) is None


# ------------------------------------------------------------ moving average


def test_moving_average_fills_the_ramp_then_tracks_the_window() -> None:
    assert moving_average([1.0, 2.0, 3.0, 4.0], 2) == [None, 1.5, 2.5, 3.5]
    assert moving_average([1.0, 2.0, 3.0], 1) == [1.0, 2.0, 3.0]


def test_moving_average_keeps_gaps_as_gaps() -> None:
    # A window containing a missing period stays missing: no silent filling.
    assert moving_average([1.0, None, 3.0], 2) == [None, None, None]
    assert moving_average([1.0, None, 3.0], 1) == [1.0, None, 3.0]


def test_moving_average_rejects_a_zero_window() -> None:
    with pytest.raises(ValueError):
        moving_average([1.0], 0)


def test_moving_average_result_matches_input_length() -> None:
    values = [float(i) for i in range(10)]
    assert len(moving_average(values, 7)) == 10
