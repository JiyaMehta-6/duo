"""Decision intelligence: recommendations and their measured outcomes."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, WorkspaceScopedMixin, utcnow
from app.models.enums import Priority, RecommendationStatus


class Recommendation(Base, TimestampMixin, WorkspaceScopedMixin):
    """An evidence-backed business recommendation.

    Every field required by the spec: title, problem detected, supporting
    metrics, evidence, impact estimate, confidence, suggested action,
    priority, source module, status and outcome tracking.
    """

    __tablename__ = "recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    problem_detected: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # Metrics that triggered the recommendation: [{"name": "repeat_rate", ...}]
    supporting_metrics: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    # Traceable evidence: {"module": "customer_intelligence", "filters": {...}}
    evidence: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    impact_estimate: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # 0..1 evidence strength / statistical confidence
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    suggested_action: Mapped[str] = mapped_column(Text, nullable=False, default="")
    priority: Mapped[Priority] = mapped_column(String(16), nullable=False, default=Priority.MEDIUM)
    source_module: Mapped[str] = mapped_column(String(40), nullable=False, default="rules")
    status: Mapped[RecommendationStatus] = mapped_column(
        String(24), nullable=False, default=RecommendationStatus.DETECTED
    )
    detected_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    outcomes: Mapped[list[RecommendationOutcome]] = relationship(
        back_populates="recommendation", cascade="all, delete-orphan"
    )


class RecommendationOutcome(Base):
    """Recorded result of acting (or not acting) on a recommendation."""

    __tablename__ = "recommendation_outcomes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    recommendation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("recommendations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Was the recommendation useful? Explicitly recorded per the spec.
    was_useful: Mapped[bool | None] = mapped_column(nullable=True)
    metric_before: Mapped[float | None] = mapped_column(Float, nullable=True)
    metric_after: Mapped[float | None] = mapped_column(Float, nullable=True)
    metric_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    measured_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    recommendation: Mapped[Recommendation] = relationship(back_populates="outcomes")
