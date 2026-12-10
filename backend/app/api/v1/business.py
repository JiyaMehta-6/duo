"""Business Intelligence endpoints: P&L, contribution reports, CSV export.

All routes are read-only (`data:read`), model-aware and computed through the
shared analytics engine, so a number here is identical to the same metric in
a series or scorecard (ADR-013).

- B2C gets a profit & loss statement built from registered metrics
  (revenue, COGS, gross profit, refunds, net revenue).
- B2B gets an MRR waterfall (beginning → new − churned → ending) that always
  reconciles, because every subscription window is counted on exactly one
  side of each row.
- Ranked reports show contribution: revenue per product (B2C) and MRR per
  account (B2B).
- `analytics/export` streams any of these as CSV reflecting the active
  filters (range, granularity, metric).
"""

from __future__ import annotations

import csv
import io
from collections.abc import Sequence
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.api.v1.analytics import (
    ReadAccess,
    _granularity,
    _metric_or_404,
    _model,
    _resolve_range,
    _round,
    build_scorecard,
)
from app.models.b2b import Account, Subscription
from app.models.commerce import Product, Transaction, TransactionItem
from app.models.enums import BusinessModel, SubscriptionStatus, TransactionStatus
from app.schemas import PnlOut, PnlRowOut, RankedItemOut, RankedReportOut
from app.services.analytics import stats as statistics
from app.services.analytics.buckets import Granularity, previous_range
from app.services.analytics.engine import (
    LIVE_SUBSCRIPTION_STATUSES,
    EvaluationContext,
    _dt_span,
    _float,
)
from app.services.analytics.registry import DEFAULT_SCORECARD, MetricDefinition, get_metric

router = APIRouter(prefix="/workspaces", tags=["business"])

# B2C statement: registered metrics only, in statement order.
PNL_B2C_KEYS: tuple[str, ...] = (
    "revenue",
    "cogs",
    "gross_margin",
    "margin_rate",
    "refunds",
    "net_revenue",
)

# B2B waterfall rows: (key, label, unit).
B2B_PNL_ROWS: tuple[tuple[str, str, str], ...] = (
    ("beginning_mrr", "Beginning MRR", "currency"),
    ("new_mrr", "New MRR", "currency"),
    ("churned_mrr", "Churned MRR", "currency"),
    ("net_new_mrr", "Net new MRR", "currency"),
    ("ending_mrr", "Ending MRR", "currency"),
    ("arr", "ARR (ending)", "currency"),
)

REPORTS = ("scorecard", "pnl", "series")


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _row(
    key: str, label: str, unit: str, now: float | None, before: float | None
) -> PnlRowOut:
    return PnlRowOut(
        key=key,
        label=label,
        unit=unit,
        value=_round(now, unit),
        previous=_round(before, unit),
        change=_round(statistics.change(now, before), unit),
        change_pct=_round(statistics.growth_rate(now, before), "ratio"),
    )


def _b2c_pnl(db: Session, workspace_id: int, start: date, end: date) -> list[PnlRowOut]:
    current = EvaluationContext(db, workspace_id, start, end, "day")
    previous_start, previous_end = previous_range(start, end)
    previous = EvaluationContext(db, workspace_id, previous_start, previous_end, "day")
    rows: list[PnlRowOut] = []
    for key in PNL_B2C_KEYS:
        metric = get_metric(key)
        assert metric is not None  # registry and dispatch are locked together
        rows.append(
            _row(
                key,
                metric.label,
                metric.unit,
                current.run(key).total,
                previous.run(key).total,
            )
        )
    return rows


MrrWindow = tuple[date, date | None, float]


def _mrr_windows(db: Session, workspace_id: int) -> list[MrrWindow]:
    """Every real (non-trial) subscription as a (started, ended, mrr) window.

    Ended subscriptions stay in the list — they are the only honest source
    for "churned MRR" (ADR-014 defers change history, so a window is
    started_on → ended_on at the stored mrr_amount).
    """
    stmt = select(
        Subscription.started_on, Subscription.ended_on, Subscription.mrr_amount
    ).where(
        Subscription.workspace_id == workspace_id,
        Subscription.started_on.is_not(None),
        Subscription.status != SubscriptionStatus.TRIAL,
    )
    rows = db.execute(stmt).all()
    windows: list[MrrWindow] = []
    for started, ended, mrr in rows:
        assert started is not None  # filtered above; narrows for the type checker
        windows.append((started, ended, _float(mrr)))
    return windows


def _mrr_at(windows: Sequence[MrrWindow], moment: date) -> float:
    return sum(
        value
        for started, ended, value in windows
        if started <= moment and (ended is None or ended > moment)
    )


def _mrr_started(windows: Sequence[MrrWindow], start: date, end: date) -> float:
    return sum(v for s, _, v in windows if start <= s <= end)


def _mrr_ended(windows: Sequence[MrrWindow], start: date, end: date) -> float:
    return sum(v for _, e, v in windows if e is not None and start <= e <= end)


def _b2b_pnl(db: Session, workspace_id: int, start: date, end: date) -> list[PnlRowOut]:
    """MRR waterfall. Reconciles by construction: every subscription window
    appears on exactly the rows it belongs to, so
    `beginning + new − churned = ending` holds for any range."""
    windows = _mrr_windows(db, workspace_id)
    previous_start, previous_end = previous_range(start, end)

    def values(s: date, e: date) -> dict[str, float]:
        beginning = _mrr_at(windows, s)
        new = _mrr_started(windows, s, e)
        churned = _mrr_ended(windows, s, e)
        ending = _mrr_at(windows, e)
        return {
            "beginning_mrr": beginning,
            "new_mrr": new,
            "churned_mrr": churned,
            "net_new_mrr": new - churned,
            "ending_mrr": ending,
            "arr": ending * 12.0,
        }

    now = values(start, end)
    before = values(previous_start, previous_end)
    return [
        _row(key, label, unit, now[key], before[key]) for key, label, unit in B2B_PNL_ROWS
    ]


def _top_products(
    db: Session, workspace_id: int, start: date, end: date, limit: int
) -> RankedReportOut:
    """Top products by line-level revenue (tax-excluded, like `revenue`)."""
    value = func.sum(TransactionItem.line_total)

    def build(grouped: bool) -> Any:
        stmt: Any = (
            select(Product.sku, Product.name, value)
            if grouped
            else select(value)
        ).select_from(TransactionItem)
        stmt = stmt.join(Transaction, TransactionItem.transaction_id == Transaction.id)
        stmt = stmt.join(Product, TransactionItem.product_id == Product.id)
        stmt = stmt.where(
            Transaction.workspace_id == workspace_id,
            Transaction.status == TransactionStatus.PAID,
            *_dt_span(Transaction.ordered_at, start, end),
        )
        if grouped:
            stmt = stmt.group_by(Product.id).order_by(value.desc()).limit(limit)
        return stmt

    total = _float(db.execute(build(grouped=False)).scalar())
    rows = db.execute(build(grouped=True)).all()
    items = [
        RankedItemOut(
            key=str(sku),
            label=str(name),
            value=_float(row_value),
            share=_float(row_value) / total if total else 0.0,
        )
        for sku, name, row_value in rows
    ]
    return RankedReportOut(
        range={"from": start.isoformat(), "to": end.isoformat()},
        total=total,
        items=items,
    )


def _top_accounts(
    db: Session, workspace_id: int, start: date, end: date, limit: int
) -> RankedReportOut:
    """MRR concentration: live subscriptions per account as of the range end."""
    live = (
        Subscription.workspace_id == workspace_id,
        Subscription.status.in_(tuple(LIVE_SUBSCRIPTION_STATUSES)),
        Subscription.started_on.is_not(None),
        Subscription.started_on <= end,
        or_(Subscription.ended_on.is_(None), Subscription.ended_on > end),
    )
    value = func.sum(Subscription.mrr_amount)
    total = _float(db.execute(select(func.coalesce(value, 0)).where(*live)).scalar())
    rows = db.execute(
        select(Account.name, value)
        .select_from(Subscription)
        .join(Account, Subscription.account_id == Account.id)
        .where(*live)
        .group_by(Account.id)
        .order_by(value.desc())
        .limit(limit)
    ).all()
    items = [
        RankedItemOut(
            key=str(name),
            label=str(name),
            value=_float(row_value),
            share=_float(row_value) / total if total else 0.0,
        )
        for name, row_value in rows
    ]
    return RankedReportOut(
        range={"from": start.isoformat(), "to": end.isoformat()},
        total=total,
        items=items,
    )


def _scorecard_metrics(
    model: BusinessModel, requested: str | None
) -> list[MetricDefinition]:
    """Either the model's default strip or a comma-separated key list."""
    if requested is None:
        metrics: list[MetricDefinition] = []
        for key in DEFAULT_SCORECARD[model]:
            metric = get_metric(key)
            assert metric is not None  # defaults are validated by the registry tests
            metrics.append(metric)
        return metrics
    metrics = []
    for part in requested.split(","):
        if part.strip():
            metrics.append(_metric_or_404(part.strip(), model))
    if not metrics:
        raise HTTPException(status_code=422, detail="'keys' did not contain any metric keys.")
    return metrics


# --------------------------------------------------------------------------- #
# Endpoints
# --------------------------------------------------------------------------- #


@router.get("/{workspace_id}/pnl", response_model=PnlOut)
def profit_and_loss(
    ctx: ReadAccess,
    db: DbSession,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
) -> PnlOut:
    """Profit & loss (B2C) or MRR waterfall (B2B) for a range, each row
    compared with the equal-length previous period."""
    model = _model(ctx)
    start, end = _resolve_range(date_from, date_to)
    rows = (
        _b2c_pnl(db, ctx.workspace_id, start, end)
        if model is BusinessModel.B2C
        else _b2b_pnl(db, ctx.workspace_id, start, end)
    )
    return PnlOut(
        business_model=model.value,
        range={"from": start.isoformat(), "to": end.isoformat()},
        rows=rows,
    )


@router.get("/{workspace_id}/revenue-by-product", response_model=RankedReportOut)
def revenue_by_product(
    ctx: ReadAccess,
    db: DbSession,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
) -> RankedReportOut:
    """Top products by line-level revenue for B2C workspaces."""
    if _model(ctx) is not BusinessModel.B2C:
        raise HTTPException(status_code=404, detail="Products exist only in a B2C workspace")
    start, end = _resolve_range(date_from, date_to)
    return _top_products(db, ctx.workspace_id, start, end, limit)


@router.get("/{workspace_id}/mrr-by-account", response_model=RankedReportOut)
def mrr_by_account(
    ctx: ReadAccess,
    db: DbSession,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
) -> RankedReportOut:
    """MRR concentration across accounts for B2B workspaces."""
    if _model(ctx) is not BusinessModel.B2B:
        raise HTTPException(status_code=404, detail="Subscriptions exist only in a B2B workspace")
    start, end = _resolve_range(date_from, date_to)
    return _top_accounts(db, ctx.workspace_id, start, end, limit)


@router.get("/{workspace_id}/analytics/export")
def export_report(
    ctx: ReadAccess,
    db: DbSession,
    report: Annotated[str, Query(description="scorecard | pnl | series")] = "scorecard",
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    granularity: Granularity | None = None,
    metric: Annotated[str | None, Query(description="Required for report=series")] = None,
) -> Response:
    """Download the current view as CSV, reflecting the active filters."""
    if report not in REPORTS:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown report '{report}'. Choose one of: {', '.join(REPORTS)}.",
        )
    model = _model(ctx)
    start, end = _resolve_range(date_from, date_to)

    buffer = io.StringIO()
    writer = csv.writer(buffer)

    if report == "scorecard":
        writer.writerow(["metric", "label", "value", "previous", "change", "change_pct"])
        for item in build_scorecard(
            db, ctx.workspace_id, _scorecard_metrics(model, metric), start, end
        ):
            writer.writerow(
                [item.key, item.label, item.value, item.previous, item.change, item.change_pct]
            )
    elif report == "pnl":
        writer.writerow(["row", "label", "value", "previous", "change", "change_pct"])
        rows = (
            _b2c_pnl(db, ctx.workspace_id, start, end)
            if model is BusinessModel.B2C
            else _b2b_pnl(db, ctx.workspace_id, start, end)
        )
        for row in rows:
            writer.writerow(
                [row.key, row.label, row.value, row.previous, row.change, row.change_pct]
            )
    else:  # series
        if metric is None:
            raise HTTPException(
                status_code=422,
                detail="report=series requires a 'metric' parameter.",
            )
        definition = _metric_or_404(metric, model)
        granular = _granularity(start, end, granularity)
        result = EvaluationContext(db, ctx.workspace_id, start, end, granular).run(
            definition.key
        )
        writer.writerow(["period", definition.key])
        for period, value in result.series:
            writer.writerow([period, _round(value, definition.unit)])

    filename = f"duo-{report}-{start.isoformat()}_{end.isoformat()}.csv"
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
