"""Event stream: product usage events and feature adoption.

Events are the raw material for Product Intelligence (DAU/WAU/MAU, funnels,
retention, activation, feature adoption). They reference either a B2C
customer or a B2B account - never both.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, WorkspaceScopedMixin, utcnow


class Feature(Base, TimestampMixin, WorkspaceScopedMixin):
    """A trackable product feature (B2B adoption, B2C engagement)."""

    __tablename__ = "features"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    stage: Mapped[str] = mapped_column(String(24), nullable=False, default="planned")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    feature_events: Mapped[list[FeatureEvent]] = relationship(
        back_populates="feature", cascade="all, delete-orphan"
    )


class Event(Base, WorkspaceScopedMixin):
    """A single occurrence of a product/business event.

    Known types (kept as strings so imports can introduce new ones):
    page_view, signup, login, product_view, add_to_cart, checkout, purchase,
    feature_used, subscription_started, subscription_cancelled.
    """

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    received_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    # Exactly one subject, depending on the workspace's business model.
    customer_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=True, index=True
    )
    account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=True, index=True
    )
    # For anonymous/external actors (e.g. pre-signup visitors, imported IDs)
    subject_ref: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    session_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    feature_key: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    properties: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    source: Mapped[str] = mapped_column(String(16), nullable=False, default="api")


class FeatureEvent(Base, WorkspaceScopedMixin):
    """Aggregated feature usage record (adoption analysis)."""

    __tablename__ = "feature_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    feature_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("features.id", ondelete="CASCADE"), nullable=False, index=True
    )
    account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=True, index=True
    )
    customer_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=True, index=True
    )
    occurred_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    usage_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    properties: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    feature: Mapped[Feature] = relationship(back_populates="feature_events")
