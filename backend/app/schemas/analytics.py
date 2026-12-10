"""Schemas for the analytics API: metric catalog, series and scorecard."""

from __future__ import annotations

from pydantic import BaseModel, Field


class MetricInfoOut(BaseModel):
    """One metric as the registry defines it — the only formula clients see."""

    key: str
    label: str
    description: str
    formula: str
    unit: str
    category: str
    kind: str


class MetricCatalogOut(BaseModel):
    """Every metric computable for this workspace's business model."""

    business_model: str
    dimensions: list[str]
    metrics: list[MetricInfoOut]


class RangeOut(BaseModel):
    """The inclusive date range a result was computed over."""

    date_from: str = Field(alias="from")
    date_to: str = Field(alias="to")

    model_config = {"populate_by_name": True}


class PointOut(BaseModel):
    """One bucket of a series; `value` is null for undefined ratios."""

    period: str
    value: float | None


class StatsOut(BaseModel):
    """Descriptive statistics over the series' period values."""

    count: int
    min: float | None
    max: float | None
    mean: float | None
    median: float | None
    p90: float | None
    stddev: float | None


class ComparisonOut(BaseModel):
    """Period-over-period change against the equal-length previous range."""

    previous_total: float | None
    change: float | None
    change_pct: float | None


class BreakdownItemOut(BaseModel):
    """One dimension value's contribution to the range total."""

    key: str
    value: float | None


class SeriesOut(BaseModel):
    """A metric evaluated over a range: series, total, statistics, optional
    comparison, breakdown and moving average."""

    metric: MetricInfoOut
    range: RangeOut
    granularity: str
    points: list[PointOut]
    total: float | None
    stats: StatsOut
    comparison: ComparisonOut | None
    breakdown: list[BreakdownItemOut] | None
    moving_average: list[PointOut] | None


class ScorecardItemOut(BaseModel):
    """One KPI on the scorecard: value now versus the previous period."""

    key: str
    label: str
    unit: str
    value: float | None
    previous: float | None
    change: float | None
    change_pct: float | None


class ScorecardOut(BaseModel):
    """Several metrics' totals in one round trip (drives the Overview strip)."""

    range: RangeOut
    items: list[ScorecardItemOut]
