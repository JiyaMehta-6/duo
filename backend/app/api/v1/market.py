"""Market Intelligence: competitors, pricing/feature matrix, local sentiment.

Everything here is computed from stored rows — competitor profiles, price
points and reviews — plus the on-prem lexicon scorer in
``app.services.sentiment`` (ADR-021): no network calls, no paid APIs.

Evidence vs. assumption: every competitor, product, price and review carries
its ``evidence_source`` (``manual`` / ``import`` / ``public_data``) and the
API reports it on every row, so imported evidence is never blurred with a
manual guess.

Market data is not model-scoped: both B2B and B2C workspaces track
competitors, so there is no 404 matrix here — only empty lists.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import DbSession, WorkspaceContext, require_permission
from app.api.v1.analytics import ReadAccess, _resolve_range
from app.models.events import Feature
from app.models.market import Competitor, CompetitorPrice, CompetitorProduct, ReviewSentiment
from app.schemas.market import (
    CompetitorListOut,
    CompetitorOut,
    CompetitorProductOut,
    FeatureGapListOut,
    FeatureGapOut,
    PriceOut,
    ReviewCreateIn,
    ReviewOut,
    SentimentReportOut,
    ThemeOut,
)
from app.services.analytics.engine import _dt_span
from app.services.sentiment import THEMES, analyze

router = APIRouter(prefix="/workspaces", tags=["market"])

WriteAccess = Annotated[WorkspaceContext, Depends(require_permission("data:write"))]

# A feature at one of these stages counts as "we ship it" for gap analysis.
SHIPPED_STAGES = frozenset({"released", "live", "shipped", "ga"})

# opportunity = 0.6 · competitor coverage + 0.4 · demand (ADR-021).
COVERAGE_WEIGHT = 0.6
DEMAND_WEIGHT = 0.4


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _latest_prices(db: Session, workspace_id: int) -> dict[int, CompetitorPrice]:
    """Newest price point per competitor product (first row wins)."""
    rows = db.execute(
        select(CompetitorPrice)
        .join(CompetitorProduct, CompetitorPrice.competitor_product_id == CompetitorProduct.id)
        .join(Competitor, CompetitorProduct.competitor_id == Competitor.id)
        .where(Competitor.workspace_id == workspace_id)
        .order_by(CompetitorPrice.recorded_at.desc())
    ).scalars().all()
    latest: dict[int, CompetitorPrice] = {}
    for price in rows:
        latest.setdefault(price.competitor_product_id, price)
    return latest


def _review_scores(db: Session, workspace_id: int) -> dict[int | None, list[float]]:
    """Sentiment scores per competitor product (``None`` = unattributed)."""
    rows = db.execute(
        select(ReviewSentiment.competitor_product_id, ReviewSentiment.sentiment_score).where(
            ReviewSentiment.workspace_id == workspace_id
        )
    ).all()
    grouped: dict[int | None, list[float]] = {}
    for product_id, score in rows:
        grouped.setdefault(product_id, []).append(float(score))
    return grouped


def _mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


def _price_out(price: CompetitorPrice | None) -> PriceOut | None:
    if price is None:
        return None
    return PriceOut(
        plan_name=price.plan_name,
        price_amount=float(str(price.price_amount)),
        billing_period=price.billing_period,
        currency=price.currency,
        effective_on=price.effective_on,
        evidence_source=price.evidence_source,
    )


def _review_out(review: ReviewSentiment, name: str | None) -> ReviewOut:
    return ReviewOut(
        id=review.id,
        competitor_product_id=review.competitor_product_id,
        product=name,
        source=review.source,
        review_text=review.review_text,
        rating=review.rating,
        sentiment_score=round(float(review.sentiment_score), 4),
        sentiment_label=review.sentiment_label,
        themes=list(review.themes or []),
        reviewed_on=review.reviewed_on,
    )


# --------------------------------------------------------------------------- #
# Competitors + pricing / feature matrix
# --------------------------------------------------------------------------- #


@router.get("/{workspace_id}/competitors", response_model=CompetitorListOut)
def competitors(
    ctx: ReadAccess,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> CompetitorListOut:
    """Competitor profiles with products, feature matrix and latest prices."""
    ws = ctx.workspace_id
    competitor_rows = db.execute(
        select(Competitor)
        .where(Competitor.workspace_id == ws)
        .order_by(Competitor.name)
        .limit(limit)
    ).scalars().all()
    product_rows = db.execute(
        select(CompetitorProduct)
        .join(Competitor, CompetitorProduct.competitor_id == Competitor.id)
        .where(Competitor.workspace_id == ws)
        .order_by(CompetitorProduct.name)
    ).scalars().all()
    latest = _latest_prices(db, ws)
    scores = _review_scores(db, ws)
    price_rows = db.execute(
        select(CompetitorPrice)
        .join(CompetitorProduct, CompetitorPrice.competitor_product_id == CompetitorProduct.id)
        .join(Competitor, CompetitorProduct.competitor_id == Competitor.id)
        .where(Competitor.workspace_id == ws)
    ).scalars().all()

    by_competitor: dict[int, list[CompetitorProductOut]] = {}
    for product in product_rows:
        product_scores = scores.get(product.id, [])
        by_competitor.setdefault(product.competitor_id, []).append(
            CompetitorProductOut(
                id=product.id,
                name=product.name,
                category=product.category,
                description=product.description,
                features=dict(product.features or {}),
                evidence_source=product.evidence_source,
                price=_price_out(latest.get(product.id)),
                reviews=len(product_scores),
                avg_sentiment=_mean(product_scores),
            )
        )

    # Evidence tally across every market row: imported vs. assumed, by count.
    totals: dict[str, int] = {"manual": 0, "import": 0, "public_data": 0}
    for source in (
        *(row.evidence_source for row in competitor_rows),
        *(row.evidence_source for row in product_rows),
        *(row.evidence_source for row in price_rows),
    ):
        totals[source] = totals.get(source, 0) + 1

    return CompetitorListOut(
        competitors=[
            CompetitorOut(
                id=row.id,
                name=row.name,
                website=row.website,
                positioning=row.positioning,
                notes=row.notes,
                evidence_source=row.evidence_source,
                products=by_competitor.get(row.id, []),
            )
            for row in competitor_rows
        ],
        totals=totals,
        products=len(product_rows),
        price_points=len(price_rows),
    )


# --------------------------------------------------------------------------- #
# Feature gaps + opportunity scoring
# --------------------------------------------------------------------------- #


def _key_tokens(key: str) -> set[str]:
    """``audit_logs`` → {audit_logs, audit, logs} for mention matching."""
    parts = {key.lower()}
    parts.update(part for part in key.lower().split("_") if part)
    return {part for part in parts if len(part) > 2} or parts


@router.get("/{workspace_id}/feature-gaps", response_model=FeatureGapListOut)
def feature_gaps(ctx: ReadAccess, db: DbSession) -> FeatureGapListOut:
    """Where competitors out-ship us, scored by coverage and review demand.

    A gap is a feature key at least one competitor product offers that we do
    not ship (no feature row, or a stage outside ``SHIPPED_STAGES``).
    """
    ws = ctx.workspace_id
    products = db.execute(
        select(CompetitorProduct, Competitor.name)
        .join(Competitor, CompetitorProduct.competitor_id == Competitor.id)
        .where(Competitor.workspace_id == ws)
    ).all()
    our_rows = (
        db.execute(
            select(Feature).where(Feature.workspace_id == ws).order_by(Feature.name)
        )
        .scalars()
        .all()
    )
    our_stage = {row.key.lower(): row.stage for row in our_rows}

    review_rows = db.execute(
        select(ReviewSentiment.review_text).where(ReviewSentiment.workspace_id == ws)
    ).all()
    review_tokens = [set((text or "").lower().split()) for (text,) in review_rows]

    offered_by: dict[str, set[str]] = {}
    for product, competitor_name in products:
        for key, enabled in (product.features or {}).items():
            if enabled:
                offered_by.setdefault(key.lower(), set()).add(competitor_name)

    total_products = len(products)
    total_competitors = len({name for _product, name in products})
    reviews = len(review_tokens)
    gaps: list[FeatureGapOut] = []
    for key, offered in offered_by.items():
        stage = our_stage.get(key)
        if stage is not None and stage.lower() in SHIPPED_STAGES:
            continue  # we ship it: not a gap
        share = round(len(offered) / total_competitors, 4) if total_competitors else 0.0
        tokens = _key_tokens(key)
        if reviews:
            demand: float | None = round(
                sum(1 for text in review_tokens if tokens & text) / reviews, 4
            )
        else:
            demand = None
        opportunity = round(COVERAGE_WEIGHT * share + DEMAND_WEIGHT * (demand or 0.0), 4)
        gaps.append(
            FeatureGapOut(
                key=key,
                competitor_share=share,
                offered_by=sorted(offered),
                our_stage=stage,
                demand=demand,
                opportunity=opportunity,
            )
        )
    gaps.sort(key=lambda gap: (-gap.opportunity, gap.key))

    return FeatureGapListOut(
        competitor_products=total_products,
        reviews=reviews,
        our_features=[
            {"key": row.key, "name": row.name, "stage": row.stage} for row in our_rows
        ],
        gaps=gaps,
    )


# --------------------------------------------------------------------------- #
# Sentiment
# --------------------------------------------------------------------------- #


@router.get("/{workspace_id}/sentiment", response_model=SentimentReportOut)
def sentiment_report(
    ctx: ReadAccess,
    db: DbSession,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    product_id: Annotated[int | None, Query(description="Restrict to one competitor product")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> SentimentReportOut:
    """Aggregate the analysed reviews: scores, labels, themes, per product."""
    start, end = _resolve_range(date_from, date_to)
    stmt = select(ReviewSentiment).where(
        ReviewSentiment.workspace_id == ctx.workspace_id,
        *_dt_span(ReviewSentiment.recorded_at, start, end),
    )
    if product_id is not None:
        stmt = stmt.where(ReviewSentiment.competitor_product_id == product_id)
    rows = (
        db.execute(stmt.order_by(ReviewSentiment.recorded_at.desc())).scalars().all()
    )

    names = {
        row.id: row.name
        for row in db.execute(
            select(CompetitorProduct.id, CompetitorProduct.name)
            .join(Competitor, CompetitorProduct.competitor_id == Competitor.id)
            .where(Competitor.workspace_id == ctx.workspace_id)
        ).all()
    }

    scores = [float(row.sentiment_score) for row in rows]
    labels = {"positive": 0, "neutral": 0, "negative": 0}
    for row in rows:
        labels[row.sentiment_label] = labels.get(row.sentiment_label, 0) + 1

    theme_counts = {
        theme: sum(1 for row in rows if theme in (row.themes or [])) for theme in THEMES
    }
    themes = [
        ThemeOut(
            theme=theme,
            reviews=count,
            share=round(count / len(rows), 4) if rows else None,
        )
        for theme, count in sorted(theme_counts.items(), key=lambda item: (-item[1], item[0]))
        if count
    ]

    grouped: dict[int | None, list[float]] = {}
    for row in rows:
        grouped.setdefault(row.competitor_product_id, []).append(float(row.sentiment_score))
    products = [
        {
            "competitor_product_id": product,
            "product": names.get(product) if product is not None else None,
            "reviews": len(values),
            "avg_score": _mean(values),
        }
        for product, values in sorted(grouped.items(), key=lambda item: str(item[0]))
    ]

    return SentimentReportOut(
        range={"from": start.isoformat(), "to": end.isoformat()},
        reviews=len(rows),
        avg_score=_mean(scores),
        labels=labels,
        themes=themes,
        products=products,
        recent=[
            _review_out(row, names.get(row.competitor_product_id) if row.competitor_product_id else None)
            for row in rows[:limit]
        ],
    )


@router.post("/{workspace_id}/reviews", response_model=ReviewOut, status_code=201)
def create_review(
    ctx: WriteAccess,
    db: DbSession,
    payload: ReviewCreateIn,
) -> ReviewOut:
    """Analyse a review locally and store it — score, label and themes."""
    name: str | None = None
    if payload.competitor_product_id is not None:
        product = db.get(CompetitorProduct, payload.competitor_product_id)
        owner = (
            db.execute(
                select(Competitor.workspace_id)
                .join(CompetitorProduct, CompetitorProduct.competitor_id == Competitor.id)
                .where(CompetitorProduct.id == payload.competitor_product_id)
            ).scalar()
            if product is not None
            else None
        )
        if product is None or owner != ctx.workspace_id:
            raise HTTPException(status_code=404, detail="Competitor product not found")
        name = product.name

    result = analyze(payload.review_text)
    review = ReviewSentiment(
        workspace_id=ctx.workspace_id,
        competitor_product_id=payload.competitor_product_id,
        source=payload.source,
        review_text=payload.review_text,
        rating=payload.rating,
        sentiment_score=result.score,
        sentiment_label=result.label,
        themes=list(result.themes),
        reviewed_on=payload.reviewed_on,
    )
    db.add(review)
    db.commit()
    db.refresh(review)
    return _review_out(review, name)
