"""Descriptive statistics and growth helpers for the shared analytics engine.

Pure functions over plain sequences: no database access and no knowledge of
individual metrics. Every function is total — empty input yields `None` or an
empty result rather than an exception — so the API can always render a value
or an honest gap.
"""

from __future__ import annotations

from collections.abc import Sequence
from math import floor
from statistics import fmean, median, stdev
from typing import TypedDict

__all__ = [
    "Stats",
    "change",
    "describe",
    "growth_rate",
    "moving_average",
    "percentile",
]


class Stats(TypedDict):
    """Shape of the `stats` block returned by the series endpoint."""

    count: int
    min: float | None
    max: float | None
    mean: float | None
    median: float | None
    p90: float | None
    stddev: float | None


def percentile(values: Sequence[float], p: float) -> float | None:
    """`p`-th percentile (0–100) with linear interpolation between ranks.

    Returns `None` for an empty sequence. `p` is clamped into [0, 100].
    """
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (min(max(p, 0.0), 100.0) / 100.0) * (len(ordered) - 1)
    lower = floor(rank)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = rank - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def describe(values: Sequence[float]) -> Stats:
    """Summary statistics over a sequence of period values.

    Keys match the `stats` block of the series endpoint: `count` is the number
    of periods with a defined value; `stddev` is the sample standard
    deviation and stays `None` below two observations.
    """
    if not values:
        return Stats(
            count=0,
            min=None,
            max=None,
            mean=None,
            median=None,
            p90=None,
            stddev=None,
        )
    return Stats(
        count=len(values),
        min=min(values),
        max=max(values),
        mean=fmean(values),
        median=median(values),
        p90=percentile(values, 90),
        stddev=stdev(values) if len(values) > 1 else None,
    )


def change(current: float | None, previous: float | None) -> float | None:
    """Absolute difference `current - previous`; `None` when either side is."""
    if current is None or previous is None:
        return None
    return current - previous


def growth_rate(current: float | None, previous: float | None) -> float | None:
    """Relative change `(current - previous) / |previous|`.

    `None` when either side is missing or the previous value is zero — a
    division by zero is never disguised as 0% growth.
    """
    if current is None or previous is None or previous == 0:
        return None
    return (current - previous) / abs(previous)


def moving_average(values: Sequence[float | None], window: int) -> list[float | None]:
    """Trailing moving average of length `window`.

    Position `i` is the mean of the `window` values ending at `i` and is `None`
    unless every value in that window exists — gaps stay gaps instead of being
    silently filled. The result always has the same length as `values`.
    """
    if window < 1:
        raise ValueError("window must be at least 1")
    result: list[float | None] = []
    for i in range(len(values)):
        span = values[max(0, i - window + 1) : i + 1]
        if len(span) < window or any(value is None for value in span):
            result.append(None)
        else:
            result.append(fmean([value for value in span if value is not None]))
    return result
