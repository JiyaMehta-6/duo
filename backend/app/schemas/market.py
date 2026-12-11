"""Response models for the Market Intelligence endpoints (Phase 7)."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field, field_validator

__all__ = [
    "CompetitorListOut",
    "CompetitorOut",
    "CompetitorProductOut",
    "FeatureGapListOut",
    "FeatureGapOut",
    "PriceOut",
    "ReviewCreateIn",
    "ReviewOut",
    "SentimentReportOut",
    "ThemeOut",
]


class PriceOut(BaseModel):
    """The most recent recorded price point for a competitor product."""

    plan_name: str
    price_amount: float
    billing_period: str
    currency: str
    effective_on: date | None
    evidence_source: str = Field(description="manual | import | public_data")


class CompetitorProductOut(BaseModel):
    id: int
    name: str
    category: str
    description: str
    features: dict[str, bool] = Field(description="Feature matrix, e.g. {'sso': true}")
    evidence_source: str
    price: PriceOut | None = Field(description="Latest price point, null if never recorded")
    reviews: int = Field(description="Reviews analysed for this product")
    avg_sentiment: float | None = Field(description="Mean score of those reviews, null if none")


class CompetitorOut(BaseModel):
    id: int
    name: str
    website: str
    positioning: str
    notes: str
    evidence_source: str
    products: list[CompetitorProductOut]


class CompetitorListOut(BaseModel):
    competitors: list[CompetitorOut]
    totals: dict[str, int] = Field(
        description="Rows per evidence_source: manual / import / public_data"
    )
    products: int
    price_points: int


class FeatureGapOut(BaseModel):
    key: str = Field(description="Feature key as the competitors spell it")
    competitor_share: float = Field(description="Share of competitors offering it (distinct names)")
    offered_by: list[str] = Field(description="Competitor names that offer it, largest first")
    our_stage: str | None = Field(description="Our feature stage, null when we have no such feature")
    demand: float | None = Field(
        description="Share of reviews mentioning the key; null when no reviews exist"
    )
    opportunity: float = Field(
        description="0.6·competitor_share + 0.4·demand (demand contributes 0 without reviews)"
    )


class FeatureGapListOut(BaseModel):
    competitor_products: int
    reviews: int
    our_features: list[dict[str, str]] = Field(description="Our features: key, name, stage")
    gaps: list[FeatureGapOut]


class ThemeOut(BaseModel):
    theme: str
    reviews: int
    share: float | None = Field(description="reviews with the theme ÷ all reviews, null if none")


class ReviewOut(BaseModel):
    id: int
    competitor_product_id: int | None
    product: str | None = Field(description="Competitor product name, null for unattributed reviews")
    source: str
    review_text: str
    rating: float | None
    sentiment_score: float
    sentiment_label: str
    themes: list[str]
    reviewed_on: date | None


class SentimentReportOut(BaseModel):
    range: dict[str, str | None]
    reviews: int
    avg_score: float | None = Field(description="Mean score across reviews, null if none")
    labels: dict[str, int] = Field(description="Counts for positive / neutral / negative")
    themes: list[ThemeOut]
    products: list[dict] = Field(description="Per-product review counts and mean scores")
    recent: list[ReviewOut] = Field(description="Most recent reviews, newest first")


class ReviewCreateIn(BaseModel):
    review_text: str = Field(min_length=1, max_length=8000)
    rating: float | None = Field(default=None, ge=0, le=5)
    competitor_product_id: int | None = None
    source: str = Field(default="manual", min_length=1, max_length=40)
    reviewed_on: date | None = None

    @field_validator("review_text")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        """Whitespace is not a review: reject it with the same 422 as empty."""
        text = value.strip()
        if not text:
            raise ValueError("review_text must not be blank")
        return text
