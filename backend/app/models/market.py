"""Market & competitive intelligence: competitors, products, prices, reviews."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, WorkspaceScopedMixin, utcnow

MONEY = Numeric(14, 2)


class Competitor(Base, TimestampMixin, WorkspaceScopedMixin):
    """A competitor profile. `evidence_source` separates imported evidence
    from manual assumptions (spec: never blur the two)."""

    __tablename__ = "competitors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    website: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    positioning: Mapped[str] = mapped_column(Text, nullable=False, default="")
    evidence_source: Mapped[str] = mapped_column(
        String(16), nullable=False, default="manual", doc="manual | import | public_data"
    )
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")

    products: Mapped[list[CompetitorProduct]] = relationship(
        back_populates="competitor", cascade="all, delete-orphan"
    )


class CompetitorProduct(Base):
    """A product offered by a competitor."""

    __tablename__ = "competitor_products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    competitor_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("competitors.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # Feature matrix: {"sso": true, "api": true, "audit_logs": false}
    features: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    evidence_source: Mapped[str] = mapped_column(String(16), nullable=False, default="manual")

    competitor: Mapped[Competitor] = relationship(back_populates="products")
    prices: Mapped[list[CompetitorPrice]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )


class CompetitorPrice(Base):
    """A price point for a competitor product at a point in time."""

    __tablename__ = "competitor_prices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    competitor_product_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("competitor_products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    plan_name: Mapped[str] = mapped_column(String(80), nullable=False, default="standard")
    price_amount: Mapped[object] = mapped_column(MONEY, nullable=False, default=0)
    billing_period: Mapped[str] = mapped_column(
        String(16), nullable=False, default="monthly", doc="monthly | annual | one_time"
    )
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="USD")
    effective_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    evidence_source: Mapped[str] = mapped_column(String(16), nullable=False, default="manual")
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    product: Mapped[CompetitorProduct] = relationship(back_populates="prices")


class ReviewSentiment(Base):
    """Locally analysed customer review (sentiment computed free, on-prem)."""

    __tablename__ = "review_sentiments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workspace_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    competitor_product_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("competitor_products.id", ondelete="CASCADE"), nullable=True, index=True
    )
    source: Mapped[str] = mapped_column(String(40), nullable=False, default="manual")
    review_text: Mapped[str] = mapped_column(Text, nullable=False)
    rating: Mapped[float | None] = mapped_column(Float, nullable=True)
    # -1.0 (negative) .. +1.0 (positive), computed by local lexicon analysis
    sentiment_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    sentiment_label: Mapped[str] = mapped_column(String(16), nullable=False, default="neutral")
    # Extracted themes: ["pricing", "onboarding"]
    themes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    reviewed_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
