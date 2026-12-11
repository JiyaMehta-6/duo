"""Metric computation for the shared analytics engine.

Three strategies, chosen by the metric's `kind` (see `registry.py`):

- **flow** — sums/counts over a period. Grouped by day in SQL with the
  portable `date()` expression (valid on SQLite and PostgreSQL), then folded
  into week/month buckets in Python. Distinct-count metrics stream
  `(day, entity)` pairs and count Python-side sets, so a customer who orders
  twice in a week is counted once for that week.
- **stock** — a value evaluated *as of* each bucket end (MRR, totals). Rows
  are fetched once and evaluated per date in Python because the "live at D"
  predicate differs per bucket and cannot be a single GROUP BY.
- **derived** — composed from other metrics (ratios, differences), so each
  part has exactly one implementation everywhere it is used.

Every query is workspace-scoped; a caller-supplied id never reaches SQL
without passing through the workspace filter first.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Account, Customer, Product, Subscription, Transaction, TransactionItem
from app.models.enums import SubscriptionStatus, TransactionStatus
from app.services.analytics.buckets import (
    Bucket,
    Granularity,
    bucket_label,
    fold_days,
    make_buckets,
)

__all__ = [
    "ComputedMetric",
    "EvaluationContext",
    "UnsupportedBreakdown",
]

# Statuses that count towards recurring revenue: trials are deliberately out.
LIVE_SUBSCRIPTION_STATUSES = (SubscriptionStatus.ACTIVE, SubscriptionStatus.PAST_DUE)

DimTarget = tuple[Any, tuple[tuple[Any, Any], ...], Any]
# A breakdown target: (dimension expression, extra joins, explicit FROM entity).


class UnsupportedBreakdown(Exception):
    """A dimension the engine cannot compute for this metric."""


# --------------------------------------------------------------------------- #
# Shared value helpers
# --------------------------------------------------------------------------- #


def _float(value: Any) -> float:
    """SQL aggregates come back as Decimal/None; the engine speaks floats."""
    return float(value or 0)


def _safe_div(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator is None or denominator == 0:
        return None
    return numerator / denominator


def _dt_span(column: Any, start: date, end: date) -> tuple[Any, ...]:
    """Inclusive ``[start, end]`` over a datetime column."""
    return (
        column >= datetime.combine(start, time.min),
        column < datetime.combine(end + timedelta(days=1), time.min),
    )


def _day_span(column: Any, start: date, end: date) -> tuple[Any, ...]:
    """Inclusive ``[start, end]`` over a date column."""
    return (column >= start, column <= end)


def _sorted_breakdown(
    values: Mapping[str, float | None],
) -> list[tuple[str, float | None]]:
    """Largest first; a `None` (undefined ratio) sinks to the bottom."""
    return sorted(
        values.items(),
        key=lambda item: (item[1] is None, -(item[1] or 0.0), item[0]),
    )


# --------------------------------------------------------------------------- #
# Result shape and evaluation context
# --------------------------------------------------------------------------- #


class ComputedMetric:
    """One metric's answer for a range: per-bucket series, range total and
    an optional dimension breakdown."""

    __slots__ = ("series", "total", "breakdown")

    def __init__(
        self,
        series: Sequence[tuple[str, float | None]],
        total: float | None,
        breakdown: list[tuple[str, float | None]] | None = None,
    ) -> None:
        self.series = list(series)
        self.total = total
        self.breakdown = breakdown


class EvaluationContext:
    """Memoised evaluation of every metric over one range and granularity."""

    def __init__(
        self,
        db: Session,
        workspace_id: int,
        start: date,
        end: date,
        granularity: Granularity,
    ) -> None:
        self.db = db
        self.workspace_id = workspace_id
        self.start = start
        self.end = end
        self.granularity = granularity
        self.buckets: list[Bucket] = make_buckets(start, end, granularity)
        self._memo: dict[tuple[str, str | None], ComputedMetric] = {}

    def run(self, key: str, dimension: str | None = None) -> ComputedMetric:
        """Compute (or reuse) a metric, optionally broken down by a dimension."""
        cached = self._memo.get((key, dimension))
        if cached is not None:
            return cached
        computer = COMPUTE.get(key)
        if computer is None:
            raise KeyError(key)
        result = computer(self, dimension)
        self._memo[(key, dimension)] = result
        return result

    # ----- helpers shared by the computers -------------------------------- #

    def series(self, values: dict[str, float]) -> list[tuple[str, float | None]]:
        """Zero-fill a bucket-keyed mapping across the full bucket list."""
        return [(bucket.label, values.get(bucket.label, 0.0)) for bucket in self.buckets]

    def day_series(self, per_day: dict[str, float]) -> list[tuple[str, float | None]]:
        return self.series(fold_days(per_day, self.granularity))


# --------------------------------------------------------------------------- #
# Flow primitives (SQL)
# --------------------------------------------------------------------------- #


def _flow(
    ctx: EvaluationContext,
    date_col: Any,
    agg: Any,
    *,
    filters: Iterable[Any],
    joins: Sequence[tuple[Any, Any]] = (),
    from_entity: Any = None,
) -> tuple[dict[str, float], float]:
    """``(per-day values, range total)`` for a sum/count aggregate."""
    day = func.date(date_col)

    def build(grouped: bool) -> Any:
        stmt = select(day.label("period_day"), agg) if grouped else select(agg)
        if from_entity is not None:
            stmt = stmt.select_from(from_entity)
        for model, onclause in joins:
            stmt = stmt.join(model, onclause)
        stmt = stmt.where(*filters)
        return stmt.group_by(day) if grouped else stmt

    rows = ctx.db.execute(build(grouped=True)).all()
    per_day = {str(label): _float(value) for label, value in rows}
    total = _float(ctx.db.execute(build(grouped=False)).scalar())
    return per_day, total


def _flow_distinct(
    ctx: EvaluationContext,
    date_col: Any,
    distinct_col: Any,
    *,
    filters: Iterable[Any],
    joins: Sequence[tuple[Any, Any]] = (),
    from_entity: Any = None,
) -> tuple[dict[str, float], float]:
    """``(bucket-keyed distinct counts, range distinct total)``.

    One query returns every ``(day, entity)`` pair; sets are unioned into
    buckets so repeats inside a bucket never inflate the count.
    """
    stmt = select(func.date(date_col), distinct_col)
    if from_entity is not None:
        stmt = stmt.select_from(from_entity)
    for model, onclause in joins:
        stmt = stmt.join(model, onclause)
    pairs = ctx.db.execute(stmt.where(*filters)).all()

    folded: dict[str, set[Any]] = {}
    everything: set[Any] = set()
    for day_label, value in pairs:
        if value is None:
            continue
        label = bucket_label(date.fromisoformat(str(day_label)), ctx.granularity)
        folded.setdefault(label, set()).add(value)
        everything.add(value)
    return {label: float(len(values)) for label, values in folded.items()}, float(
        len(everything)
    )


def _flow_breakdown(
    ctx: EvaluationContext,
    dim_expr: Any,
    agg: Any,
    *,
    filters: Iterable[Any],
    joins: Sequence[tuple[Any, Any]] = (),
    from_entity: Any = None,
) -> dict[str, float]:
    """Sum/count aggregate grouped by a dimension over the whole range."""
    stmt = select(dim_expr, agg)
    if from_entity is not None:
        stmt = stmt.select_from(from_entity)
    for model, onclause in joins:
        stmt = stmt.join(model, onclause)
    rows = ctx.db.execute(stmt.where(*filters).group_by(dim_expr)).all()
    return {str(value) if value is not None else "unknown": _float(v) for value, v in rows}


def _flow_breakdown_distinct(
    ctx: EvaluationContext,
    dim_expr: Any,
    distinct_col: Any,
    *,
    filters: Iterable[Any],
    joins: Sequence[tuple[Any, Any]] = (),
    from_entity: Any = None,
) -> dict[str, float]:
    """Distinct entities per dimension value (sets, no double counting)."""
    stmt = select(dim_expr, distinct_col)
    if from_entity is not None:
        stmt = stmt.select_from(from_entity)
    for model, onclause in joins:
        stmt = stmt.join(model, onclause)
    rows = ctx.db.execute(stmt.where(*filters)).all()
    grouped: dict[str, set[Any]] = {}
    for value, entity in rows:
        if entity is None:
            continue
        grouped.setdefault(str(value) if value is not None else "unknown", set()).add(entity)
    return {key: float(len(values)) for key, values in grouped.items()}


# --------------------------------------------------------------------------- #
# Stock primitives (Python over fetched rows)
# --------------------------------------------------------------------------- #

# (live-from, live-until-exclusive, value, dimension label)
StockRow = tuple[date | None, date | None, float, str]


def _stock_values(rows: Sequence[StockRow], dates: Sequence[date]) -> list[float]:
    """Evaluate every row at each date: live from ``start`` up to (not
    including) ``end``."""
    totals: list[float] = []
    for moment in dates:
        totals.append(
            sum(
                value
                for start, end, value, _ in rows
                if start is not None
                and start <= moment
                and (end is None or end > moment)
            )
        )
    return totals


def _stock_result(
    ctx: EvaluationContext, rows: Sequence[StockRow], dimension: str | None
) -> ComputedMetric:
    """Series as of each bucket end, total as of the range end."""
    as_of_buckets = [bucket.end - timedelta(days=1) for bucket in ctx.buckets]
    series = list(
        zip(
            (bucket.label for bucket in ctx.buckets),
            _stock_values(rows, as_of_buckets),
            strict=True,
        )
    )
    total = _stock_values(rows, [ctx.end])[0]
    breakdown: list[tuple[str, float | None]] | None = None
    if dimension is not None:
        grouped: dict[str, list[StockRow]] = {}
        for row in rows:
            grouped.setdefault(row[3], []).append(row)
        breakdown = _sorted_breakdown(
            {key: _stock_values(subset, [ctx.end])[0] for key, subset in grouped.items()}
        )
    return ComputedMetric(series, total, breakdown)


# --------------------------------------------------------------------------- #
# Composition helpers for derived metrics
# --------------------------------------------------------------------------- #


def _combine(
    left: ComputedMetric,
    right: ComputedMetric,
    op: Callable[[float | None, float | None], float | None],
) -> ComputedMetric:
    """Apply ``op`` element-wise across two metrics with identical buckets."""
    series = [
        (label, op(left_value, right_value))
        for (label, left_value), (_, right_value) in zip(
            left.series, right.series, strict=True
        )
    ]
    total = op(left.total, right.total)
    breakdown: list[tuple[str, float | None]] | None = None
    if left.breakdown is not None and right.breakdown is not None:
        right_map = dict(right.breakdown)
        left_map = dict(left.breakdown)
        breakdown = _sorted_breakdown(
            {
                key: op(value, right_map.get(key, 0.0))
                for key, value in left_map.items()
            }
            | {
                key: op(left_map.get(key, 0.0), value)
                for key, value in right_map.items()
                if key not in left_map
            }
        )
    return ComputedMetric(series, total, breakdown)


def _scale(metric: ComputedMetric, factor: float) -> ComputedMetric:
    series = [
        (label, None if value is None else value * factor)
        for label, value in metric.series
    ]
    breakdown = (
        [(key, None if value is None else value * factor) for key, value in metric.breakdown]
        if metric.breakdown is not None
        else None
    )
    total = None if metric.total is None else metric.total * factor
    return ComputedMetric(series, total, breakdown)


# --------------------------------------------------------------------------- #
# B2C computers
# --------------------------------------------------------------------------- #


def _order_filters(
    ctx: EvaluationContext, statuses: Sequence[TransactionStatus]
) -> list[Any]:
    return [
        Transaction.workspace_id == ctx.workspace_id,
        Transaction.status.in_(tuple(statuses)),
        *_dt_span(Transaction.ordered_at, ctx.start, ctx.end),
    ]


def _order_dimension(dim: str) -> DimTarget:
    """Order-level dimensions: channel is on the order, country needs the
    customer (a many-to-one join, so no row multiplication).

    `category` lives on the product and needs the order-line join, which the
    caller must already have (only line-level metrics support it — see
    ADR-020): summing a line-level value across the joined lines is exact,
    while splitting an order-level value would double count."""
    if dim == "channel":
        return Transaction.channel, (), Transaction
    if dim == "country":
        return (
            Customer.country,
            ((Customer, Transaction.customer_id == Customer.id),),
            Transaction,
        )
    if dim == "category":
        return Product.category, ((Product, TransactionItem.product_id == Product.id),), Transaction
    raise UnsupportedBreakdown(dim)


def _order_flow(
    ctx: EvaluationContext,
    dim: str | None,
    *,
    statuses: Sequence[TransactionStatus],
    agg: Any,
    extra_joins: Sequence[tuple[Any, Any]] = (),
    supports: Sequence[str] = ("channel", "country"),
) -> ComputedMetric:
    filters = _order_filters(ctx, statuses)
    if dim is None:
        per_day, total = _flow(
            ctx,
            Transaction.ordered_at,
            agg,
            filters=filters,
            joins=extra_joins,
            from_entity=Transaction,
        )
        return ComputedMetric(ctx.day_series(per_day), total)

    if dim not in supports:
        raise UnsupportedBreakdown(dim)
    dim_expr, dim_joins, from_entity = _order_dimension(dim)
    joins = (*extra_joins, *dim_joins)
    per_day, total = _flow(
        ctx, Transaction.ordered_at, agg, filters=filters, joins=joins, from_entity=from_entity
    )
    breakdown = _flow_breakdown(
        ctx, dim_expr, agg, filters=filters, joins=joins, from_entity=from_entity
    )
    return ComputedMetric(ctx.day_series(per_day), total, _sorted_breakdown(breakdown))


def _compute_revenue(ctx: EvaluationContext, dim: str | None) -> ComputedMetric:
    return _order_flow(
        ctx,
        dim,
        statuses=(TransactionStatus.PAID,),
        agg=func.sum(Transaction.total - Transaction.tax),
    )


def _compute_orders(ctx: EvaluationContext, dim: str | None) -> ComputedMetric:
    return _order_flow(
        ctx, dim, statuses=(TransactionStatus.PAID,), agg=func.count(Transaction.id)
    )


def _compute_refunds(ctx: EvaluationContext, dim: str | None) -> ComputedMetric:
    return _order_flow(
        ctx,
        dim,
        statuses=(TransactionStatus.REFUNDED,),
        agg=func.sum(Transaction.total - Transaction.tax),
    )


def _compute_cogs(ctx: EvaluationContext, dim: str | None) -> ComputedMetric:
    return _order_flow(
        ctx,
        dim,
        statuses=(TransactionStatus.PAID,),
        agg=func.sum(Transaction.cost_total),
    )


def _compute_net_revenue(ctx: EvaluationContext, dim: str | None) -> ComputedMetric:
    return _combine(
        ctx.run("revenue", dim),
        ctx.run("refunds", dim),
        lambda revenue, refunds: (revenue or 0.0) - (refunds or 0.0),
    )


def _compute_gross_margin(ctx: EvaluationContext, dim: str | None) -> ComputedMetric:
    return _order_flow(
        ctx,
        dim,
        statuses=(TransactionStatus.PAID,),
        agg=func.sum(Transaction.total - Transaction.tax - Transaction.cost_total),
    )


def _compute_units_sold(ctx: EvaluationContext, dim: str | None) -> ComputedMetric:
    # Line-level quantity: the join multiplies orders, but the summed value
    # lives on the line, so each unit is counted exactly once — which is also
    # why `category` (ADR-020) is offered here and nowhere else.
    items = (TransactionItem, TransactionItem.transaction_id == Transaction.id)
    return _order_flow(
        ctx,
        dim,
        statuses=(TransactionStatus.PAID,),
        agg=func.sum(TransactionItem.quantity),
        extra_joins=(items,),
        supports=("channel", "country", "category"),
    )


def _compute_active_customers(ctx: EvaluationContext, dim: str | None) -> ComputedMetric:
    filters = _order_filters(ctx, (TransactionStatus.PAID,))
    if dim is None:
        values, total = _flow_distinct(
            ctx,
            Transaction.ordered_at,
            Transaction.customer_id,
            filters=filters,
            from_entity=Transaction,
        )
        return ComputedMetric(ctx.series(values), total)
    if dim not in ("channel", "country"):
        raise UnsupportedBreakdown(dim)
    dim_expr, dim_joins, from_entity = _order_dimension(dim)
    values, total = _flow_distinct(
        ctx,
        Transaction.ordered_at,
        Transaction.customer_id,
        filters=filters,
        joins=dim_joins,
        from_entity=from_entity,
    )
    breakdown = _flow_breakdown_distinct(
        ctx,
        dim_expr,
        Transaction.customer_id,
        filters=filters,
        joins=dim_joins,
        from_entity=from_entity,
    )
    return ComputedMetric(ctx.series(values), total, _sorted_breakdown(breakdown))


def _customer_dimension(dim: str) -> DimTarget:
    if dim == "country":
        return Customer.country, (), Customer
    if dim == "acquisition":
        return Customer.acquisition_channel, (), Customer
    raise UnsupportedBreakdown(dim)


def _compute_new_customers(ctx: EvaluationContext, dim: str | None) -> ComputedMetric:
    filters = [
        Customer.workspace_id == ctx.workspace_id,
        *_day_span(Customer.acquisition_date, ctx.start, ctx.end),
    ]
    if dim is None:
        per_day, total = _flow(
            ctx, Customer.acquisition_date, func.count(Customer.id), filters=filters,
            from_entity=Customer,
        )
        return ComputedMetric(ctx.day_series(per_day), total)
    dim_expr, _, from_entity = _customer_dimension(dim)
    per_day, total = _flow(
        ctx, Customer.acquisition_date, func.count(Customer.id), filters=filters,
        from_entity=from_entity,
    )
    breakdown = _flow_breakdown(
        ctx, dim_expr, func.count(Customer.id), filters=filters, from_entity=from_entity
    )
    return ComputedMetric(ctx.day_series(per_day), total, _sorted_breakdown(breakdown))


def _customer_stock_rows(
    ctx: EvaluationContext, dimension: str | None
) -> list[StockRow]:
    """One row per customer with an acquisition date: (acquired, None, 1, dim)."""
    stmt = select(Customer.acquisition_date)
    filters = [
        Customer.workspace_id == ctx.workspace_id,
        Customer.acquisition_date.is_not(None),
    ]
    if dimension is not None:
        dim_expr, _, _ = _customer_dimension(dimension)
        stmt = stmt.add_columns(dim_expr)
    rows: Sequence[Any] = ctx.db.execute(stmt.where(*filters)).all()
    if dimension is None:
        return [(row[0], None, 1.0, "all") for row in rows]
    return [
        (row[0], None, 1.0, str(row[1]) if row[1] is not None else "unknown")
        for row in rows
    ]


def _compute_customers_total(ctx: EvaluationContext, dim: str | None) -> ComputedMetric:
    return _stock_result(ctx, _customer_stock_rows(ctx, dim), dim)


def _compute_aov(ctx: EvaluationContext, dim: str | None) -> ComputedMetric:
    return _combine(ctx.run("revenue", dim), ctx.run("orders", dim), _safe_div)


def _compute_margin_rate(ctx: EvaluationContext, dim: str | None) -> ComputedMetric:
    return _combine(ctx.run("gross_margin", dim), ctx.run("revenue", dim), _safe_div)


def _compute_refund_rate(ctx: EvaluationContext, dim: str | None) -> ComputedMetric:
    revenue = ctx.run("revenue", dim)
    refunds = ctx.run("refunds", dim)
    settled = _combine(revenue, refunds, lambda a, b: (a or 0.0) + (b or 0.0))
    return _combine(refunds, settled, _safe_div)


# --------------------------------------------------------------------------- #
# B2B computers
# --------------------------------------------------------------------------- #


def _account_filters(ctx: EvaluationContext) -> list[Any]:
    return [Account.workspace_id == ctx.workspace_id]


def _account_dimension(dim: str) -> DimTarget:
    if dim == "segment":
        return Account.segment, (), Account
    if dim == "country":
        return Account.country, (), Account
    raise UnsupportedBreakdown(dim)


def _compute_new_accounts(ctx: EvaluationContext, dim: str | None) -> ComputedMetric:
    filters = [*_account_filters(ctx), *_day_span(Account.acquired_on, ctx.start, ctx.end)]
    if dim is None:
        per_day, total = _flow(
            ctx, Account.acquired_on, func.count(Account.id), filters=filters,
            from_entity=Account,
        )
        return ComputedMetric(ctx.day_series(per_day), total)
    dim_expr, _, from_entity = _account_dimension(dim)
    per_day, total = _flow(
        ctx, Account.acquired_on, func.count(Account.id), filters=filters,
        from_entity=from_entity,
    )
    breakdown = _flow_breakdown(
        ctx, dim_expr, func.count(Account.id), filters=filters, from_entity=from_entity
    )
    return ComputedMetric(ctx.day_series(per_day), total, _sorted_breakdown(breakdown))


def _compute_churned_accounts(ctx: EvaluationContext, dim: str | None) -> ComputedMetric:
    filters = [
        *_account_filters(ctx),
        Account.churned_on.is_not(None),
        *_day_span(Account.churned_on, ctx.start, ctx.end),
    ]
    if dim is None:
        per_day, total = _flow(
            ctx, Account.churned_on, func.count(Account.id), filters=filters,
            from_entity=Account,
        )
        return ComputedMetric(ctx.day_series(per_day), total)
    dim_expr, _, from_entity = _account_dimension(dim)
    per_day, total = _flow(
        ctx, Account.churned_on, func.count(Account.id), filters=filters,
        from_entity=from_entity,
    )
    breakdown = _flow_breakdown(
        ctx, dim_expr, func.count(Account.id), filters=filters, from_entity=from_entity
    )
    return ComputedMetric(ctx.day_series(per_day), total, _sorted_breakdown(breakdown))


def _account_stock_rows(ctx: EvaluationContext, dimension: str | None) -> list[StockRow]:
    """Accounts as (acquired_on, churned_on, 1, dim) — live while not churned."""
    stmt = select(Account.acquired_on, Account.churned_on)
    if dimension is not None:
        dim_expr, _, _ = _account_dimension(dimension)
        stmt = stmt.add_columns(dim_expr)
    rows: Sequence[Any] = ctx.db.execute(stmt.where(*_account_filters(ctx))).all()
    if dimension is None:
        return [(row[0], row[1], 1.0, "all") for row in rows]
    return [
        (row[0], row[1], 1.0, str(row[2]) if row[2] is not None else "unknown")
        for row in rows
    ]


def _live_during(rows: Sequence[StockRow], start: date, end: date) -> float:
    """Value of accounts live at any point inside ``[start, end]`` — the
    at-risk base for a churn rate (an account acquired and churned inside the
    period was still at risk during it)."""
    return sum(
        value
        for acquired, churned, value, _ in rows
        if acquired is not None
        and acquired <= end
        and (churned is None or churned >= start)
    )


def _compute_churn_rate(ctx: EvaluationContext, dim: str | None) -> ComputedMetric:
    """Churned during each bucket ÷ accounts live during that bucket.

    Both sides come from the same at-risk population, so the rate can never
    exceed 100%: an account counted in the numerator was, by definition, live
    at some point inside the period it churned in.
    """
    churned = ctx.run("churned_accounts", dim)
    rows = _account_stock_rows(ctx, dim)
    denominators = [
        _live_during(rows, bucket.start, bucket.end - timedelta(days=1))
        for bucket in ctx.buckets
    ]
    series = [
        (label, _safe_div(value, live))
        for (label, value), live in zip(churned.series, denominators, strict=True)
    ]
    total = _safe_div(churned.total, _live_during(rows, ctx.start, ctx.end))

    breakdown: list[tuple[str, float | None]] | None = None
    if churned.breakdown is not None:
        grouped: dict[str, list[StockRow]] = {}
        for row in rows:
            grouped.setdefault(row[3], []).append(row)
        live_by_dim = {
            key: _live_during(subset, ctx.start, ctx.end)
            for key, subset in grouped.items()
        }
        breakdown = _sorted_breakdown(
            {
                key: _safe_div(value, live_by_dim.get(key, 0.0))
                for key, value in churned.breakdown
            }
        )
    return ComputedMetric(series, total, breakdown)


def _subscription_rows(
    ctx: EvaluationContext, value_col: Any, dimension: str | None
) -> list[StockRow]:
    filters = [
        Subscription.workspace_id == ctx.workspace_id,
        Subscription.status.in_(tuple(LIVE_SUBSCRIPTION_STATUSES)),
        Subscription.started_on.is_not(None),
    ]
    stmt = select(Subscription.started_on, Subscription.ended_on, value_col)
    if dimension is None:
        rows = ctx.db.execute(stmt.where(*filters)).all()
        return [(row[0], row[1], _float(row[2]), "all") for row in rows]
    if dimension in ("segment", "country"):
        dim_expr = Account.segment if dimension == "segment" else Account.country
        stmt = stmt.select_from(Subscription).join(
            Account, Subscription.account_id == Account.id
        )
    elif dimension == "plan":
        dim_expr = Subscription.plan
    else:
        raise UnsupportedBreakdown(dimension)
    stmt = stmt.add_columns(dim_expr)
    rows = ctx.db.execute(stmt.where(*filters)).all()
    return [
        (row[0], row[1], _float(row[2]), str(row[3]) if row[3] is not None else "unknown")
        for row in rows
    ]


def _subscription_stock(
    ctx: EvaluationContext, dim: str | None, value_col: Any
) -> ComputedMetric:
    return _stock_result(ctx, _subscription_rows(ctx, value_col, dim), dim)


def _compute_mrr(ctx: EvaluationContext, dim: str | None) -> ComputedMetric:
    return _subscription_stock(ctx, dim, Subscription.mrr_amount)


def _compute_arr(ctx: EvaluationContext, dim: str | None) -> ComputedMetric:
    return _scale(ctx.run("mrr", dim), 12.0)


def _compute_active_subscriptions(
    ctx: EvaluationContext, dim: str | None
) -> ComputedMetric:
    return _subscription_stock(ctx, dim, func.count(Subscription.id))


def _compute_seats(ctx: EvaluationContext, dim: str | None) -> ComputedMetric:
    return _subscription_stock(ctx, dim, Subscription.seats)


def _compute_net_new_accounts(ctx: EvaluationContext, dim: str | None) -> ComputedMetric:
    return _combine(
        ctx.run("new_accounts", dim),
        ctx.run("churned_accounts", dim),
        lambda new, churned: (new or 0.0) - (churned or 0.0),
    )


# --------------------------------------------------------------------------- #
# Dispatch
# --------------------------------------------------------------------------- #

Computer = Callable[[EvaluationContext, str | None], ComputedMetric]

COMPUTE: dict[str, Computer] = {
    # B2C
    "revenue": _compute_revenue,
    "orders": _compute_orders,
    "aov": _compute_aov,
    "cogs": _compute_cogs,
    "gross_margin": _compute_gross_margin,
    "margin_rate": _compute_margin_rate,
    "refunds": _compute_refunds,
    "refund_rate": _compute_refund_rate,
    "net_revenue": _compute_net_revenue,
    "units_sold": _compute_units_sold,
    "active_customers": _compute_active_customers,
    "new_customers": _compute_new_customers,
    "customers_total": _compute_customers_total,
    # B2B
    "mrr": _compute_mrr,
    "arr": _compute_arr,
    "active_subscriptions": _compute_active_subscriptions,
    "seats": _compute_seats,
    "new_accounts": _compute_new_accounts,
    "churned_accounts": _compute_churned_accounts,
    "net_new_accounts": _compute_net_new_accounts,
    "churn_rate": _compute_churn_rate,
}
