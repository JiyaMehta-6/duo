"""Product management studio: roadmap, backlog, stories, experiments."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, WorkspaceScopedMixin, utcnow
from app.models.enums import (
    ExperimentStatus,
    FeatureStage,
    RoadmapStatus,
    StoryStatus,
)


class ProductRoadmap(Base, TimestampMixin, WorkspaceScopedMixin):
    """A roadmap milestone/group."""

    __tablename__ = "product_roadmap"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[RoadmapStatus] = mapped_column(
        String(16), nullable=False, default=RoadmapStatus.PLANNED
    )
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)


class FeatureRequest(Base, TimestampMixin, WorkspaceScopedMixin):
    """A backlog item with RICE prioritisation.

    RICE = (Reach x Impact x Confidence) / Effort - inputs are stored, the
    score is calculated by the shared scoring service (never hard-coded).
    """

    __tablename__ = "feature_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source: Mapped[str] = mapped_column(
        String(32), nullable=False, default="manual", doc="manual | analytics | decision | market"
    )
    # Optional link to the evidence that motivated the request
    evidence_ref: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="requested")
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    stage: Mapped[FeatureStage] = mapped_column(String(24), nullable=False, default=FeatureStage.IDEA)

    # RICE inputs
    reach: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    impact: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    effort: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    rice_score: Mapped[float] = mapped_column(Float, nullable=False, default=0)

    roadmap_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("product_roadmap.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # Release tracking (Phase 9): link to the tracked feature key in
    # `features`/`feature_events` and the date it shipped, so post-release
    # usage can be measured instead of guessed.
    feature_key: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    released_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_by_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    user_stories: Mapped[list[UserStory]] = relationship(
        back_populates="feature_request", cascade="all, delete-orphan"
    )


class UserStory(Base, TimestampMixin, WorkspaceScopedMixin):
    """A user story with acceptance criteria for a feature request."""

    __tablename__ = "user_stories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    feature_request_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("feature_requests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # ["Given/When/Then style criteria"]
    acceptance_criteria: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[StoryStatus] = mapped_column(
        String(16), nullable=False, default=StoryStatus.TODO
    )

    feature_request: Mapped[FeatureRequest] = relationship(back_populates="user_stories")


class Experiment(Base, TimestampMixin, WorkspaceScopedMixin):
    """An A/B experiment definition."""

    __tablename__ = "experiments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    hypothesis: Mapped[str] = mapped_column(Text, nullable=False, default="")
    primary_metric: Mapped[str] = mapped_column(String(80), nullable=False, default="conversion")
    status: Mapped[ExperimentStatus] = mapped_column(
        String(16), nullable=False, default=ExperimentStatus.DRAFT
    )
    started_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    ended_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    feature_request_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("feature_requests.id", ondelete="SET NULL"), nullable=True, index=True
    )

    results: Mapped[list[ExperimentResult]] = relationship(
        back_populates="experiment", cascade="all, delete-orphan"
    )


class ExperimentResult(Base):
    """Per-variant measurement of an experiment."""

    __tablename__ = "experiment_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    experiment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    variant: Mapped[str] = mapped_column(String(40), nullable=False)
    sample_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    metric_value: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    conversion_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    lift: Mapped[float | None] = mapped_column(Float, nullable=True)
    p_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_significant: Mapped[bool] = mapped_column(default=False, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    experiment: Mapped[Experiment] = relationship(back_populates="results")
