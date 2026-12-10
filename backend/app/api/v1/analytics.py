"""Analytics endpoints: metric catalog, time series and scorecards.

Reading metrics requires only `data:read` — every member, including viewers,
may see the numbers; nothing here mutates state. All computation goes through
the shared engine (`app.services.analytics`), so a metric's value is
identical whether it arrives as a series, a scorecard or (from Phase 4 on) a
dashboard panel.

Authorisation follows the platform rules: workspace membership is checked by
the dependency chain, an unknown metric or one that does not belong to this
workspace's business model is a 404, and malformed parameters are a 422 with
an actionable message.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import DbSession, WorkspaceContext, require_permission
from app.models.base import utcnow
from app.models.enums import BusinessModel
from app.schemas import (
    BreakdownItemOut,
    ComparisonOut,
    MetricCatalogOut,
    MetricInfoOut,
    PointOut,
    RangeOut,
    ScorecardItemOut,
    ScorecardOut,
    SeriesOut,
    StatsOut,
)
from app.services.analytics import stats as statistics
from app.services.analytics.buckets import (
    MAX_POINTS,
    MAX_RANGE_DAYS,
    Granularity,
    default_range,
    make_buckets,
    previous_range,
)
from app.services.analytics.engine import EvaluationContext, UnsupportedBreakdown
from app.services.analytics.registry import (
    DEFAULT_SCORECARD,
    DIMENSIONS,
    MetricDefinition,
    dimensions_for,
    get_metric,
    metrics_for,
)

router = APIRouter(prefix="/workspaces", tags=["analytics"])

ReadAccess = Annotated[WorkspaceContext, Depends(require_permission("data:read"))]

# Rounding by unit: money to cents, ratios to four decimals, counts whole.
PLACES = {"currency": 2, "ratio": 4, "count": 0}


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _round(value: float | None, unit: str) -> float | None:
    if value is None:
        return None
    return round(value, PLACES[unit])


def _model(ctx: WorkspaceContext) -> BusinessModel:
    # SQLite hands the column back as a plain str; coerce at the boundary.
    return BusinessModel(ctx.workspace.business_model)


def _resolve_range(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    """Default to the last 90 days; reject inverted or absurd ranges."""
    end = date_to or utcnow().date()
    start = date_from or default_range(end)[0]
    if start > end:
        raise HTTPException(status_code=422, detail="The 'from' date must not be after 'to'.")
    if (end - start).days + 1 > MAX_RANGE_DAYS:
        raise HTTPException(
            status_code=422,
            detail=f"That range spans more than {MAX_RANGE_DAYS} days. Pick a shorter window.",
        )
    return start, end


def _granularity(start: date, end: date, requested: Granularity | None) -> Granularity:
    """Pick a sensible default and refuse ranges that would explode into
    unbounded point lists."""
    span = (end - start).days + 1
    granularity: Granularity = requested or ("day" if span <= 92 else "week" if span <= 196 else "month")
    points = len(make_buckets(start, end, granularity))
    if points > MAX_POINTS:
        raise HTTPException(
            status_code=422,
            detail=(
                f"A {span}-day range at '{granularity}' granularity would return "
                f"{points} points (limit {MAX_POINTS}); use 'week' or 'month'."
            ),
        )
    return granularity


def _metric_or_404(key: str, model: BusinessModel) -> MetricDefinition:
    metric = get_metric(key)
    if metric is None:
        raise HTTPException(status_code=404, detail=f"Metric '{key}' not found")
    if not metric.applies_to(model):
        raise HTTPException(
            status_code=404,
            detail=f"Metric '{key}' is not available for a {model.value} workspace",
        )
    return metric


def _check_breakdown(metric: MetricDefinition, breakdown: str | None, model: BusinessModel) -> None:
    if breakdown is None:
        return
    available = dimensions_for(model)
    if breakdown not in DIMENSIONS or breakdown not in available:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Unknown breakdown '{breakdown}' for a {model.value} workspace. "
                f"Choose one of: {', '.join(available) or 'none'}."
            ),
        )
    if breakdown not in metric.breakdowns:
        allowed = ", ".join(metric.breakdowns) or "none"
        raise HTTPException(
            status_code=422,
            detail=f"Metric '{metric.key}' cannot be broken down by '{breakdown}'. "
            f"Choose one of: {allowed}.",
        )


def _info(metric: MetricDefinition) -> MetricInfoOut:
    return MetricInfoOut(
        key=metric.key,
        label=metric.label,
        description=metric.description,
        formula=metric.formula,
        unit=metric.unit,
        category=metric.category,
        kind=metric.kind,
    )


def _range_out(start: date, end: date) -> RangeOut:
    return RangeOut(**{"from": start.isoformat(), "to": end.isoformat()})


def build_scorecard(
    db: Session,
    workspace_id: int,
    metrics: Sequence[MetricDefinition],
    start: date,
    end: date,
) -> list[ScorecardItemOut]:
    """Totals for each metric vs the equal-length previous period.

    Shared by the scorecard endpoint and the CSV export so both report
    byte-identical numbers.
    """
    previous_start, previous_end = previous_range(start, end)
    current = EvaluationContext(db, workspace_id, start, end, "day")
    previous = EvaluationContext(db, workspace_id, previous_start, previous_end, "day")

    items: list[ScorecardItemOut] = []
    for metric in metrics:
        now = current.run(metric.key).total
        before = previous.run(metric.key).total
        items.append(
            ScorecardItemOut(
                key=metric.key,
                label=metric.label,
                unit=metric.unit,
                value=_round(now, metric.unit),
                previous=_round(before, metric.unit),
                change=_round(statistics.change(now, before), metric.unit),
                change_pct=_round(statistics.growth_rate(now, before), "ratio"),
            )
        )
    return items


# --------------------------------------------------------------------------- #
# Endpoints
# --------------------------------------------------------------------------- #


@router.get("/{workspace_id}/metrics", response_model=MetricCatalogOut)
def list_metrics(ctx: ReadAccess) -> MetricCatalogOut:
    """Every metric this workspace can compute, plus its dimensions."""
    model = _model(ctx)
    return MetricCatalogOut(
        business_model=model.value,
        dimensions=dimensions_for(model),
        metrics=[_info(metric) for metric in metrics_for(model)],
    )


@router.get("/{workspace_id}/metrics/{key}/series", response_model=SeriesOut)
def metric_series(
    ctx: ReadAccess,
    db: DbSession,
    key: str,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    granularity: Granularity | None = None,
    breakdown: str | None = None,
    compare: Annotated[bool, Query(description="Add the equal-length previous period")] = True,
    moving_average: Annotated[
        int | None, Query(alias="moving_average", ge=2, description="Trailing window")
    ] = None,
) -> SeriesOut:
    """One metric over a range: zero-filled series, total, statistics, the
    previous-period comparison and an optional dimension breakdown."""
    model = _model(ctx)
    metric = _metric_or_404(key, model)
    _check_breakdown(metric, breakdown, model)
    start, end = _resolve_range(date_from, date_to)
    granularity_final = _granularity(start, end, granularity)

    try:
        result = EvaluationContext(db, ctx.workspace_id, start, end, granularity_final).run(
            metric.key, breakdown
        )
    except UnsupportedBreakdown as exc:  # registry/engine disagreement guard
        raise HTTPException(status_code=422, detail=f"Unsupported breakdown '{exc}'.") from exc

    points = [
        PointOut(period=period, value=_round(value, metric.unit))
        for period, value in result.series
    ]
    raw_stats = statistics.describe([value for _, value in result.series if value is not None])
    stats = StatsOut(
        count=raw_stats["count"],
        min=_round(raw_stats["min"], metric.unit),
        max=_round(raw_stats["max"], metric.unit),
        mean=_round(raw_stats["mean"], metric.unit),
        median=_round(raw_stats["median"], metric.unit),
        p90=_round(raw_stats["p90"], metric.unit),
        stddev=_round(raw_stats["stddev"], metric.unit),
    )

    comparison: ComparisonOut | None = None
    if compare:
        previous_start, previous_end = previous_range(start, end)
        previous = EvaluationContext(
            db, ctx.workspace_id, previous_start, previous_end, granularity_final
        ).run(metric.key)
        comparison = ComparisonOut(
            previous_total=_round(previous.total, metric.unit),
            change=_round(statistics.change(result.total, previous.total), metric.unit),
            change_pct=_round(statistics.growth_rate(result.total, previous.total), "ratio"),
        )

    ma_points: list[PointOut] | None = None
    if moving_average is not None:
        if moving_average > len(result.series):
            raise HTTPException(
                status_code=422,
                detail=(
                    f"A {moving_average}-period moving average needs at least "
                    f"{moving_average} periods; this range has {len(result.series)}."
                ),
            )
        windows = statistics.moving_average(
            [value for _, value in result.series], moving_average
        )
        ma_points = [
            PointOut(period=period, value=_round(value, metric.unit))
            for (period, _), value in zip(result.series, windows, strict=True)
        ]

    breakdown_out: list[BreakdownItemOut] | None = None
    if result.breakdown is not None:
        breakdown_out = [
            BreakdownItemOut(key=dim, value=_round(value, metric.unit))
            for dim, value in result.breakdown
        ]

    return SeriesOut(
        metric=_info(metric),
        range=_range_out(start, end),
        granularity=granularity_final,
        points=points,
        total=_round(result.total, metric.unit),
        stats=stats,
        comparison=comparison,
        breakdown=breakdown_out,
        moving_average=ma_points,
    )


@router.get("/{workspace_id}/scorecard", response_model=ScorecardOut)
def scorecard(
    ctx: ReadAccess,
    db: DbSession,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    keys: Annotated[str | None, Query(description="Comma-separated metric keys")] = None,
) -> ScorecardOut:
    """Several metrics' range totals versus the previous equal-length range —
    one round trip for the Overview KPI strip."""
    model = _model(ctx)
    start, end = _resolve_range(date_from, date_to)

    if keys:
        requested = [part.strip() for part in keys.split(",") if part.strip()]
        if not requested:
            raise HTTPException(status_code=422, detail="'keys' did not contain any metric keys.")
    else:
        requested = list(DEFAULT_SCORECARD[model])

    # Preserve order, drop duplicates, validate every key against the model.
    unique: list[str] = list(dict.fromkeys(requested))
    metrics = [_metric_or_404(key, model) for key in unique]

    items = build_scorecard(db, ctx.workspace_id, metrics, start, end)
    return ScorecardOut(range=_range_out(start, end), items=items)
