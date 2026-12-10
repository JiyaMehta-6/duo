"""Time buckets: the calendar arithmetic behind every series.

Ranges are inclusive dates (`from` … `to`); buckets are half-open
(`start` inclusive, `end` exclusive). Day labels are ISO dates, week labels
are ISO week numbers (`2026-W49`, weeks start Monday) and month labels are
`YYYY-MM`. Series are always built from a complete bucket list so periods
with no data appear as explicit zeros instead of vanishing.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

__all__ = [
    "Bucket",
    "Granularity",
    "bucket_label",
    "default_range",
    "fold_days",
    "make_buckets",
    "previous_range",
]

Granularity = Literal["day", "week", "month"]

GRANULARITIES: tuple[Granularity, ...] = ("day", "week", "month")

# Guard rails: refuse pathological ranges before any query runs.
MAX_RANGE_DAYS = 366 * 5
MAX_POINTS = 400


@dataclass(frozen=True)
class Bucket:
    """One period of a series."""

    label: str
    start: date  # inclusive
    end: date  # exclusive


def make_buckets(start: date, end: date, granularity: Granularity) -> list[Bucket]:
    """Every bucket covering the inclusive range ``[start, end]``.

    The first and last bucket may extend beyond the range (a partial week or
    month); values are still filtered to the range by the query layer, so a
    partial edge bucket shows only in-range data.
    """
    if end < start:
        raise ValueError("end must not be before start")
    buckets: list[Bucket] = []
    if granularity == "day":
        day = start
        while day <= end:
            buckets.append(Bucket(day.isoformat(), day, day + timedelta(days=1)))
            day += timedelta(days=1)
        return buckets

    if granularity == "week":
        cursor = start - timedelta(days=start.weekday())  # Monday of first week
        while cursor <= end:
            buckets.append(
                Bucket(_week_label(cursor), cursor, cursor + timedelta(days=7))
            )
            cursor += timedelta(days=7)
        return buckets

    cursor = start.replace(day=1)
    while cursor <= end:
        next_month = _next_month(cursor)
        buckets.append(Bucket(cursor.strftime("%Y-%m"), cursor, next_month))
        cursor = next_month
    return buckets


def bucket_label(day: date, granularity: Granularity) -> str:
    """The label of the bucket a given day belongs to."""
    if granularity == "day":
        return day.isoformat()
    if granularity == "week":
        return _week_label(day)
    return day.strftime("%Y-%m")


def fold_days(per_day: dict[str, float], granularity: Granularity) -> dict[str, float]:
    """Fold ``YYYY-MM-DD`` keyed values into week or month buckets.

    Day-granularity input is returned unchanged (copy).
    """
    if granularity == "day":
        return dict(per_day)
    folded: dict[str, float] = {}
    for day_label, value in per_day.items():
        label = bucket_label(date.fromisoformat(day_label), granularity)
        folded[label] = folded.get(label, 0.0) + value
    return folded


def previous_range(start: date, end: date) -> tuple[date, date]:
    """The equal-length period immediately before ``[start, end]``."""
    length = (end - start).days + 1
    previous_end = start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=length - 1)
    return previous_start, previous_end


def default_range(today: date, days: int = 90) -> tuple[date, date]:
    """The last ``days`` days ending on ``today`` (inclusive)."""
    return today - timedelta(days=days - 1), today


def _week_label(day: date) -> str:
    iso = day.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def _next_month(month: date) -> date:
    if month.month == 12:
        return date(month.year + 1, 1, 1)
    return date(month.year, month.month + 1, 1)
