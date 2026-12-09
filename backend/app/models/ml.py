"""Machine learning registry: models, training runs and persisted predictions."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, WorkspaceScopedMixin, utcnow
from app.models.enums import ModelRunStatus, ModelTaskType


class ModelRegistry(Base, TimestampMixin, WorkspaceScopedMixin):
    """A logical model (e.g. `revenue_forecast`, `customer_churn`)."""

    __tablename__ = "model_registry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    task_type: Mapped[ModelTaskType] = mapped_column(String(24), nullable=False)
    target: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    # Feature list and problem statement, shown in the UI
    features: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    problem_definition: Mapped[str] = mapped_column(Text, nullable=False, default="")
    algorithm: Mapped[str] = mapped_column(String(80), nullable=False, default="")

    runs: Mapped[list[ModelRun]] = relationship(
        back_populates="model", cascade="all, delete-orphan", order_by="ModelRun.version"
    )


class ModelRun(Base):
    """One training run with its evaluation metrics and artefact path."""

    __tablename__ = "model_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("model_registry.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[ModelRunStatus] = mapped_column(
        String(16), nullable=False, default=ModelRunStatus.PENDING
    )
    # {"mae": ..., "rmse": ..., "r2": ...} or {"precision": ..., "recall": ..., "f1": ...}
    metrics: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    # Honest limits: {"small_dataset": true, "note": "..."}
    limitations: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    train_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    test_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    validation_strategy: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    artifact_path: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    model: Mapped[ModelRegistry] = relationship(back_populates="runs")


class Prediction(Base, WorkspaceScopedMixin):
    """A persisted prediction produced by a model run."""

    __tablename__ = "predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_run_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("model_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    entity_type: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    # Primary numeric output (probability, forecast value, risk score)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Full output incl. intervals/classes: {"class": "churn", "proba": 0.82}
    output: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    for_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
