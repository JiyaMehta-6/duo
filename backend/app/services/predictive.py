"""Local, dependency-free predictive models (ADR-022).

Three small, fully documented estimators — no downloads, no external
services, no black boxes:

- **forecast**: ordinary least-squares trend fitted on a time-aware holdout
  (the last 20 % of the series, at least 2 points) so the reported error is
  measured on data the fit never saw;
- **anomaly detection**: Iglewicz–Hoaglin modified z-scores
  (``0.6745·(x − median) / MAD``), flagged above 3.5;
- **churn risk**: a transparent weighted score over recency, purchase
  frequency and order cadence, with every component returned alongside it.

Every estimator refuses to run on data that is too small instead of
returning a plausible-looking number (ADR-004).
"""

from __future__ import annotations

import statistics
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import TypedDict

__all__ = [
    "CHURN_WEIGHTS",
    "MIN_FORECAST_POINTS",
    "ANOMALY_THRESHOLD",
    "ForecastResult",
    "InsufficientData",
    "churn_risk",
    "detect_anomalies",
    "fit_forecast",
    "predict",
]

MIN_FORECAST_POINTS = 6  # below this a trend is noise, not a forecast
SMALL_DATASET_POINTS = 12  # under this we still forecast, but flag it
HOLDOUT_RATIO = 0.2
HOLDOUT_MIN = 2
ANOMALY_THRESHOLD = 3.5

# Churn risk components and weights (they sum to 1.0).
CHURN_WEIGHTS = {"recency": 0.5, "frequency": 0.3, "cadence": 0.2}


class InsufficientData(ValueError):
    """The dataset is too small to model honestly."""


class ChurnScore(TypedDict):
    risk: float
    label: str
    components: dict[str, float]


# --------------------------------------------------------------------------- #
# Forecasting
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class ForecastResult:
    """Fitted trend plus holdout error and honest limitations."""

    slope: float
    intercept: float
    metrics: dict[str, float | None]
    train_rows: int
    test_rows: int
    sigma: float
    limitations: dict[str, object] = field(default_factory=dict)


def fit_trend(xs: Sequence[float], ys: Sequence[float]) -> tuple[float, float]:
    """Least-squares line ``y = slope·x + intercept``."""
    n = len(xs)
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    denom = sum((x - mean_x) ** 2 for x in xs)
    slope = 0.0 if denom == 0 else sum(
        (x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True)
    ) / denom
    return slope, mean_y - slope * mean_x


def fit_forecast(values: Sequence[float], *, metric_unit: str = "count") -> ForecastResult:
    """Fit a trend with a time-aware holdout; raise `InsufficientData` below
    `MIN_FORECAST_POINTS` observations."""
    n = len(values)
    if n < MIN_FORECAST_POINTS:
        raise InsufficientData(
            f"A forecast needs at least {MIN_FORECAST_POINTS} periods; this range has {n}. "
            "Widen the date range or pick a coarser granularity."
        )

    holdout = min(max(HOLDOUT_MIN, round(n * HOLDOUT_RATIO)), n - 4)
    train = list(values[: n - holdout])
    test = list(values[n - holdout :])

    slope, intercept = fit_trend(list(range(len(train))), train)
    predicted = [slope * x + intercept for x in range(len(train), n)]

    errors = [p - y for p, y in zip(predicted, test, strict=True)]
    mae = sum(abs(e) for e in errors) / len(errors)
    rmse = (sum(e**2 for e in errors) / len(errors)) ** 0.5
    nonzero = [y for y in test if y != 0]
    mape: float | None = None
    if len(nonzero) == len(test) and test:
        mape = sum(abs((p - y) / y) for p, y in zip(predicted, test, strict=True)) / len(test)

    # Refit on every point for the extrapolation, and measure the residual
    # spread for the prediction interval.
    full_slope, full_intercept = fit_trend(list(range(n)), values)
    residuals = [
        y - (full_slope * x + full_intercept) for x, y in enumerate(values)
    ]
    sigma = (sum(r**2 for r in residuals) / n) ** 0.5

    return ForecastResult(
        slope=full_slope,
        intercept=full_intercept,
        metrics={
            "mae": round(mae, 4),
            "rmse": round(rmse, 4),
            "mape": round(mape, 4) if mape is not None else None,
        },
        train_rows=len(train),
        test_rows=len(test),
        sigma=round(sigma, 4),
        limitations={
            "small_dataset": n < SMALL_DATASET_POINTS,
            "note": (
                f"Trained on {len(train)} periods and validated on the last {test and len(test)}. "
                f"Trend only: no seasonality or external drivers are modelled. "
                f"Intervals are ±1.96·RMSE residuals ({'small' if n < SMALL_DATASET_POINTS else 'adequate'} dataset)."
            ),
            "metric_unit": metric_unit,
        },
    )


def predict(result: ForecastResult, start_index: int, horizon: int) -> list[tuple[float, float, float]]:
    """``(value, lower, upper)`` for `horizon` periods past the history."""
    band = 1.96 * result.sigma
    points: list[tuple[float, float, float]] = []
    for step in range(horizon):
        value = result.slope * (start_index + step) + result.intercept
        points.append((value, value - band, value + band))
    return points


# --------------------------------------------------------------------------- #
# Anomaly detection
# --------------------------------------------------------------------------- #


def detect_anomalies(
    values: Sequence[float],
) -> tuple[list[float | None], list[bool], float, float]:
    """Modified z-scores (Iglewicz–Hoaglin) per point.

    Returns ``(z_scores, flags, median, mad)``. When the series is constant
    (``MAD = 0``) the z-score is undefined: equal points score ``0.0`` and any
    deviation is flagged with a ``None`` z-score rather than a fake number.
    """
    median = float(statistics.median(values))
    mad = float(statistics.median([abs(v - median) for v in values]))
    z_scores: list[float | None] = []
    flags: list[bool] = []
    for value in values:
        if mad == 0:
            z: float | None = 0.0 if value == median else None
            flagged = value != median
        else:
            z = round(0.6745 * (value - median) / mad, 4)
            flagged = abs(z) > ANOMALY_THRESHOLD
        z_scores.append(z)
        flags.append(flagged)
    return z_scores, flags, median, mad


# --------------------------------------------------------------------------- #
# Churn risk
# --------------------------------------------------------------------------- #


def churn_risk(last_days: float, orders: int, avg_gap_days: float | None) -> ChurnScore:
    """Transparent churn risk in ``[0, 1]`` with its components exposed.

    - `recency` (0.5): days since the last paid order ÷ 90, capped at 1.
    - `frequency` (0.3): 1 − min(1, orders ÷ 5) — few orders is riskier.
    - `cadence` (0.2): mean days between orders ÷ 60, capped at 1 (0 when
      the customer has a single order, which says nothing about cadence).
    """
    recency = min(1.0, max(0.0, last_days) / 90)
    frequency = 1.0 - min(1.0, orders / 5)
    cadence = 0.0 if avg_gap_days is None else min(1.0, max(0.0, avg_gap_days) / 60)
    risk = round(
        CHURN_WEIGHTS["recency"] * recency
        + CHURN_WEIGHTS["frequency"] * frequency
        + CHURN_WEIGHTS["cadence"] * cadence,
        4,
    )
    label = "high" if risk >= 0.6 else "medium" if risk >= 0.35 else "low"
    return {
        "risk": risk,
        "label": label,
        "components": {
            "recency": round(recency, 4),
            "frequency": round(frequency, 4),
            "cadence": round(cadence, 4),
        },
    }
