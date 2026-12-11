"""Pydantic schemas for Predictive Intelligence (Phase 8)."""

from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.analytics import MetricInfoOut, PointOut, RangeOut


class ForecastPointOut(BaseModel):
    """One projected period with its prediction interval."""

    period: str
    value: float
    lower: float
    upper: float


class ForecastOut(BaseModel):
    """Trend fitted on the range with time-aware holdout error (ADR-022)."""

    metric: MetricInfoOut
    range: RangeOut
    granularity: str
    horizon: int
    history: list[PointOut]
    forecast: list[ForecastPointOut]
    fit: dict[str, float | None]
    train_rows: int
    test_rows: int
    limitations: dict[str, Any]


class AnomalyPointOut(BaseModel):
    """One period with its modified z-score; `z` is null when MAD is 0."""

    period: str
    value: float
    z: float | None
    flagged: bool


class AnomalyReportOut(BaseModel):
    """Iglewicz–Hoaglin modified z-scores over the range (ADR-022)."""

    metric: MetricInfoOut
    range: RangeOut
    granularity: str
    points: list[AnomalyPointOut]
    threshold: float
    median: float
    mad: float
    anomalies: int


class ChurnCustomerOut(BaseModel):
    """One customer's transparent risk score and value estimate."""

    customer_id: int
    email: str
    risk: float
    label: str
    components: dict[str, float]
    orders: int
    last_order_on: str | None
    value: float
    clv_estimate: float


class ChurnReportOut(BaseModel):
    """Customer risk scores for the range; B2C only (ADR-022)."""

    range: RangeOut
    customers_scored: int
    high: int
    medium: int
    low: int
    customers: list[ChurnCustomerOut]
    note: str


class ModelRunOut(BaseModel):
    """One training run: metrics, honest limitations and validation strategy."""

    id: int
    version: int
    status: str
    metrics: dict[str, Any]
    limitations: dict[str, Any]
    train_rows: int
    test_rows: int
    validation_strategy: str
    created_at: str


class ModelOut(BaseModel):
    """A registry entry with its run history (newest first)."""

    id: int
    model_key: str
    display_name: str
    task_type: str
    target: str
    algorithm: str
    runs: list[ModelRunOut]


class ModelListOut(BaseModel):
    models: list[ModelOut]


class PredictionOut(BaseModel):
    id: int
    entity_type: str
    entity_id: int
    score: float | None
    output: dict[str, Any]
    for_date: str | None


class ModelDetailOut(BaseModel):
    model: ModelOut
    predictions: list[PredictionOut]


class TrainIn(BaseModel):
    """Optional knobs for a training run; sensible per-model defaults."""

    model_config = {"populate_by_name": True}

    metric: str | None = Field(
        default=None, description="Metric to model (forecast/anomaly); default per business model"
    )
    horizon: int | None = Field(default=None, ge=1, le=183, description="Forecast horizon in days")
    date_from: date | None = Field(default=None, alias="from")
    date_to: date | None = Field(default=None, alias="to")
