"""Customer Intelligence endpoints: RFM, cohorts, value and account health.

All routes are read-only (`data:read`), model-aware and computed from the
stored rows through plain SQL — no numbers are invented:

- `rfm`, `cohorts` and `customer-value` describe B2C buyers (paid orders).
- `account-health` describes B2B accounts (subscriptions).
- CAC is returned as an explicit `null` because DUO stores no marketing
  spend; a made-up acquisition cost would be worse than an honest gap.

RFM scores are min–max normalised to 1–5 **within the selected range's
buyers** (ADR-018): raw recency/frequency/monetary travel alongside the
scores, so nothing is hidden behind the label.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.api.v1.analytics import ReadAccess, _model, _resolve_range, _round
from app.models.b2b import Account, Subscription
from app.models.commerce import Customer, Transaction
from app.models.enums import (
    AccountStatus,
    BusinessModel,
    SubscriptionStatus,
    TransactionStatus,
)
from app.schemas import (
    AccountHealthListOut,
    AccountHealthOut,
    CohortCellOut,
    CohortOut,
    CohortRowOut,
    CustomerValueOut,
    RfmCustomerOut,
    RfmOut,
    RfmSegmentOut,
)
from app.services.analytics.engine import (
    LIVE_SUBSCRIPTION_STATUSES,
    _dt_span,
    _float,
)

router = APIRouter(prefix="/workspaces", tags=["customers"])

# RFM segment rules applied to the 1–5 scores, in order (first match wins).
SEGMENTS: tuple[tuple[str, str], ...] = (
    ("champions", "Champions"),
    ("loyal", "Loyal"),
    ("new", "New"),
    ("at_risk", "At risk"),
    ("hibernating", "Hibernating"),
)

CAC_NOTE = (
    "CAC is not computed: DUO stores no marketing spend, so there is nothing "
    "to divide by. Import spend data to enable it."
)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _b2c_only(ctx: ReadAccess) -> None:
    if _model(ctx) is not BusinessModel.B2C:
        raise HTTPException(status_code=404, detail="Buyers exist only in a B2C workspace")


def _b2b_only(ctx: ReadAccess) -> None:
    if _model(ctx) is not BusinessModel.B2B:
        raise HTTPException(status_code=404, detail="Accounts exist only in a B2B workspace")


def _score(value: Decimal, low: Decimal, high: Decimal, *, higher_is_better: bool) -> int:
    """Min–max normalise to 1–5; a flat distribution scores the midpoint 3."""
    if high == low:
        return 3
    ratio = (value - low) / (high - low) if higher_is_better else (high - value) / (high - low)
    scaled = 1 + int(ratio * 4)  # ratio ∈ (0,1] → 1..5
    return max(1, min(5, scaled))


def _segment(r: int, f: int, m: int) -> str:
    """Ordered RFM rules — first match wins (documented in ADR-018)."""
    if r >= 4 and f >= 4 and m >= 4:
        return "champions"
    if r >= 4 and f >= 3:
        return "loyal"
    if r >= 3:
        return "new"  # median-or-better recency, still low frequency
    if f >= 3:
        return "at_risk"  # used to buy often, now quiet
    return "hibernating"


def _paid_orders(db: Session, workspace_id: int, start: date, end: date):
    """Per-customer aggregates of paid orders inside [start, end]."""
    stmt = (
        select(
            Transaction.customer_id,
            func.count(Transaction.id),
            func.sum(Transaction.total - Transaction.tax),
            func.min(Transaction.ordered_at),
            func.max(Transaction.ordered_at),
        )
        .where(
            Transaction.workspace_id == workspace_id,
            Transaction.status == TransactionStatus.PAID,
            *_dt_span(Transaction.ordered_at, start, end),
        )
        .group_by(Transaction.customer_id)
    )
    return db.execute(stmt).all()


def _first_orders(db: Session, workspace_id: int) -> dict[int, datetime]:
    """First paid order ever per customer (all history, not just the range)."""
    stmt = (
        select(Transaction.customer_id, func.min(Transaction.ordered_at))
        .where(
            Transaction.workspace_id == workspace_id,
            Transaction.status == TransactionStatus.PAID,
        )
        .group_by(Transaction.customer_id)
    )
    return {row[0]: row[1] for row in db.execute(stmt).all()}


def _labels(db: Session, workspace_id: int, ids: list[int]) -> dict[int, str]:
    if not ids:
        return {}
    stmt = select(Customer.id, Customer.email).where(
        Customer.workspace_id == workspace_id, Customer.id.in_(ids)
    )
    return {row[0]: row[1] for row in db.execute(stmt).all()}


# --------------------------------------------------------------------------- #
# Endpoints
# --------------------------------------------------------------------------- #


@router.get("/{workspace_id}/rfm", response_model=RfmOut)
def rfm(
    ctx: ReadAccess,
    db: DbSession,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
) -> RfmOut:
    """RFM scores and segment distribution for buyers active in the range."""
    _b2c_only(ctx)
    start, end = _resolve_range(date_from, date_to)

    rows = _paid_orders(db, ctx.workspace_id, start, end)
    if not rows:
        return RfmOut(
            range={"from": start.isoformat(), "to": end.isoformat()},
            total_buyers=0,
            customers=[],
            segments=[],
        )

    labels = _labels(db, ctx.workspace_id, [row[0] for row in rows])
    # Raw inputs: recency in days from the range end, frequency, monetary.
    raw = [
        (
            customer_id,
            (end - last.date()).days,
            int(count),
            Decimal(monetary or 0),
        )
        for customer_id, count, monetary, _first, last in rows
    ]
    recencies = [Decimal(r[1]) for r in raw]
    frequencies = [Decimal(r[2]) for r in raw]
    monetarys = [r[3] for r in raw]
    r_lo, r_hi = min(recencies), max(recencies)
    f_lo, f_hi = min(frequencies), max(frequencies)
    m_lo, m_hi = min(monetarys), max(monetarys)

    customers: list[RfmCustomerOut] = []
    counts: dict[str, int] = {key: 0 for key, _ in SEGMENTS}
    for customer_id, recency, frequency, monetary in raw:
        r = _score(Decimal(recency), r_lo, r_hi, higher_is_better=False)
        f = _score(Decimal(frequency), f_lo, f_hi, higher_is_better=True)
        m = _score(monetary, m_lo, m_hi, higher_is_better=True)
        segment = _segment(r, f, m)
        counts[segment] += 1
        customers.append(
            RfmCustomerOut(
                id=customer_id,
                label=labels.get(customer_id, f"customer-{customer_id}"),
                recency_days=recency,
                frequency=frequency,
                monetary=_round(float(monetary), "currency") or 0.0,
                r=r,
                f=f,
                m=m,
                segment=segment,
            )
        )

    # Best customers first: total score, then spend.
    customers.sort(key=lambda c: (-(c.r + c.f + c.m), -c.monetary, c.id))
    total = len(customers)
    segments = [
        RfmSegmentOut(
            key=key,
            label=label,
            customers=counts[key],
            share=round(counts[key] / total, 4),
        )
        for key, label in SEGMENTS
        if counts[key] > 0
    ]
    return RfmOut(
        range={"from": start.isoformat(), "to": end.isoformat()},
        total_buyers=total,
        customers=customers[:limit],
        segments=segments,
    )


def _month_index(day: date) -> int:
    return day.year * 12 + (day.month - 1)


def _month_label(index: int) -> str:
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


@router.get("/{workspace_id}/cohorts", response_model=CohortOut)
def cohorts(
    ctx: ReadAccess,
    db: DbSession,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
) -> CohortOut:
    """Monthly first-purchase cohorts with retention inside the range.

    A customer belongs to the month of their **first paid order ever**;
    a member is *active* at offset k when they paid again in calendar
    month cohort+k (restricted to the selected range).
    """
    _b2c_only(ctx)
    start, end = _resolve_range(date_from, date_to)
    span = {"from": start.isoformat(), "to": end.isoformat()}

    firsts = _first_orders(db, ctx.workspace_id)
    activity: dict[int, set[int]] = {}
    order_rows = db.execute(
        select(Transaction.customer_id, Transaction.ordered_at).where(
            Transaction.workspace_id == ctx.workspace_id,
            Transaction.status == TransactionStatus.PAID,
            *_dt_span(Transaction.ordered_at, start, end),
        )
    ).all()
    for customer_id, ordered_at in order_rows:
        activity.setdefault(customer_id, set()).add(_month_index(ordered_at.date()))

    start_month, end_month = _month_index(start), _month_index(end)
    members: dict[int, list[int]] = {}
    for customer_id, first in firsts.items():
        first_month = _month_index(first.date())
        if start_month <= first_month <= end_month and customer_id in activity:
            members.setdefault(first_month, []).append(customer_id)

    rows: list[CohortRowOut] = []
    for cohort_month in sorted(members):
        cohort_members = members[cohort_month]
        size = len(cohort_members)
        periods = []
        for offset in range(0, end_month - cohort_month + 1):
            month = cohort_month + offset
            active = sum(1 for cid in cohort_members if month in activity[cid])
            periods.append(
                CohortCellOut(
                    offset=offset,
                    active=active,
                    retention=round(active / size, 4) if size else 0.0,
                )
            )
        rows.append(CohortRowOut(cohort=_month_label(cohort_month), size=size, periods=periods))
    return CohortOut(range=span, cohorts=rows)


@router.get("/{workspace_id}/customer-value", response_model=CustomerValueOut)
def customer_value(
    ctx: ReadAccess,
    db: DbSession,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
) -> CustomerValueOut:
    """Historical value of the range's buyers: repeat behaviour and CLV proxy.

    `revenue_per_customer` is deliberately *historical* — predictive CLV
    belongs to Phase 8. `cac` is always null (see `note`).
    """
    _b2c_only(ctx)
    start, end = _resolve_range(date_from, date_to)

    rows = _paid_orders(db, ctx.workspace_id, start, end)
    firsts = _first_orders(db, ctx.workspace_id)

    paying = len(rows)
    orders = sum(int(row[1]) for row in rows)
    revenue = float(sum(Decimal(row[2] or 0) for row in rows))
    repeat = sum(1 for row in rows if int(row[1]) >= 2)
    lifespans = [
        (last.date() - first.date()).days for _cid, _n, _rev, first, last in rows
    ]
    new_customers = sum(
        1
        for first in firsts.values()
        if start <= first.date() <= end
    )

    def mean(values: list[float | int]) -> float | None:
        return round(sum(values) / len(values), 4) if values else None

    return CustomerValueOut(
        range={"from": start.isoformat(), "to": end.isoformat()},
        paying_customers=paying,
        new_customers=new_customers,
        orders=orders,
        revenue=_round(revenue, "currency") or 0.0,
        revenue_per_customer=_round(revenue / paying, "currency") if paying else None,
        avg_orders_per_customer=round(orders / paying, 4) if paying else None,
        repeat_rate=round(repeat / paying, 4) if paying else None,
        avg_lifespan_days=mean(lifespans),
        cac=None,
        note=CAC_NOTE,
    )


@router.get("/{workspace_id}/account-health", response_model=AccountHealthListOut)
def account_health(
    ctx: ReadAccess,
    db: DbSession,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
) -> AccountHealthListOut:
    """Per-account MRR, tenure, renewal and a health label — all from data."""
    _b2b_only(ctx)
    start, end = _resolve_range(date_from, date_to)

    accounts = db.execute(
        select(Account)
        .where(
            Account.workspace_id == ctx.workspace_id,
            Account.status != AccountStatus.PROSPECT,
        )
        .order_by(Account.name)
    ).scalars().all()

    live_subs = db.execute(
        select(Subscription).where(
            Subscription.workspace_id == ctx.workspace_id,
            Subscription.status.in_(tuple(LIVE_SUBSCRIPTION_STATUSES)),
            Subscription.started_on.is_not(None),
            Subscription.started_on <= end,
            or_(Subscription.ended_on.is_(None), Subscription.ended_on > end),
        )
    ).scalars().all()
    trials = {
        sub.account_id
        for sub in db.execute(
            select(Subscription).where(
                Subscription.workspace_id == ctx.workspace_id,
                Subscription.status == SubscriptionStatus.TRIAL,
                Subscription.started_on.is_not(None),
                Subscription.started_on <= end,
                or_(Subscription.ended_on.is_(None), Subscription.ended_on > end),
            )
        ).scalars().all()
    }
    by_account: dict[int, list[Subscription]] = {}
    for sub in live_subs:
        by_account.setdefault(sub.account_id, []).append(sub)

    results: list[AccountHealthOut] = []
    for account in accounts:
        subs = by_account.get(account.id, [])
        mrr = sum(_float(sub.mrr_amount) for sub in subs)
        seats = sum(int(sub.seats or 0) for sub in subs)
        renewals = sorted(
            sub.renewal_on for sub in subs if sub.renewal_on is not None
        )
        renewal_on = renewals[0] if renewals else None

        flags: list[str] = []
        churned = account.status == AccountStatus.CHURNED or (
            account.churned_on is not None and account.churned_on <= end
        )
        if account.status == AccountStatus.ON_HOLD:
            flags.append("on_hold")
        if any(sub.status == SubscriptionStatus.PAST_DUE for sub in subs):
            flags.append("past_due")
        if renewal_on is not None and (renewal_on - end).days <= 30:
            flags.append("renewal_due")

        if churned:
            health = "churned"
        elif account.id in trials:
            health = "trial"
        elif "renewal_due" in flags:
            health = "renewal_due"
        else:
            health = "active"

        results.append(
            AccountHealthOut(
                id=account.id,
                name=account.name,
                segment=account.segment,
                status=str(account.status),
                health=health,
                mrr=_round(mrr, "currency") or 0.0,
                seats=seats,
                tenure_days=(end - account.acquired_on).days
                if account.acquired_on is not None
                else None,
                renewal_on=renewal_on.isoformat() if renewal_on else None,
                flags=flags,
            )
        )

    results.sort(key=lambda a: (-a.mrr, a.name))
    return AccountHealthListOut(
        range={"from": start.isoformat(), "to": end.isoformat()},
        total_mrr=_round(sum(a.mrr for a in results), "currency") or 0.0,
        accounts=results,
    )
