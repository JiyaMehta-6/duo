"""Shared analytics engine: metric registry, aggregations and statistics.

Every DUO module computes a KPI through this package — one definition per
metric (`registry.py`), one implementation per computation (`engine.py`) and
one set of statistical helpers (`stats.py`).
"""

from app.services.analytics.buckets import (
    Bucket,
    Granularity,
    default_range,
    make_buckets,
    previous_range,
)
from app.services.analytics.engine import ComputedMetric, EvaluationContext
from app.services.analytics.registry import (
    DEFAULT_SCORECARD,
    DIMENSIONS,
    MetricDefinition,
    dimensions_for,
    get_metric,
    metrics_for,
)
from app.services.analytics.stats import (
    change,
    describe,
    growth_rate,
    moving_average,
    percentile,
)

__all__ = [
    "DEFAULT_SCORECARD",
    "DIMENSIONS",
    "Bucket",
    "ComputedMetric",
    "EvaluationContext",
    "Granularity",
    "MetricDefinition",
    "change",
    "default_range",
    "describe",
    "dimensions_for",
    "get_metric",
    "growth_rate",
    "make_buckets",
    "metrics_for",
    "moving_average",
    "percentile",
    "previous_range",
]
