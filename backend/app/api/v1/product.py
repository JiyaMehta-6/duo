"""Product Intelligence endpoints: engagement, funnels, adoption, retention.

All routes read from the event stream (`events`, `feature_events`) through
plain SQL and are model-aware where the data is:

- `engagement`, `funnel` and `retention` work for both models (events exist
  for B2C customers and B2B accounts alike).
- `feature-adoption` is B2B-only — the seed and the schema tie feature usage
  to accounts; a B2C workspace gets 404, not an empty table.

Rates return `null` when their denominator is empty (no signups, no
subjects): an undefined rate is never reported as 0 (ADR-004/013 spirit).
A/B experiment analysis ships with the experiments themselves in Phase 9.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.api.v1.analytics import ReadAccess, _model, _resolve_range
from app.models.b2b import Account
from app.models.commerce import Customer
from app.models.enums import AccountStatus, BusinessModel
from app.models.events import Event, Feature, FeatureEvent
from app.schemas.customers import CohortCellOut, CohortRowOut
from app.schemas.product import (
    EngagementOut,
    FeatureAdoptionOut,
    FeatureUsageOut,
    FunnelOut,
    FunnelStepOut,
    ProductRetentionOut,
    SessionStatsOut,
)
from app.services.analytics.buckets import make_buckets
from app.services.analytics.engine import _dt_span

router = APIRouter(prefix="/workspaces", tags=["product"])

# Ordered defaults; users can override with ?steps=a,b,c.
DEFAULT_STEPS: dict[BusinessModel, tuple[str, ...]] = {
    BusinessModel.B2C: ("page_view", "add_to_cart", "checkout", "purchase"),
    BusinessModel.B2B: ("signup", "login", "feature_used"),
}


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _events(db: Session, workspace_id: int, start: date, end: date):
    """In-range events ordered by time: type, when, subject, session."""
    stmt = (
        select(
            Event.event_type,
            Event.occurred_at,
            Event.customer_id,
            Event.account_id,
            Event.subject_ref,
            Event.session_id,
        )
        .where(
            Event.workspace_id == workspace_id,
            *_dt_span(Event.occurred_at, start, end),
        )
        .order_by(Event.occurred_at)
    )
    return db.execute(stmt).all()


def _subject(customer_id: int | None, account_id: int | None, subject_ref: str | None) -> str | None:
    """Exactly one subject, mirroring the schema's 'one subject' rule."""
    if customer_id is not None:
        return f"c:{customer_id}"
    if account_id is not None:
        return f"a:{account_id}"
    if subject_ref:
        return f"r:{subject_ref}"
    return None


def _key(row) -> str | None:
    return _subject(row[2], row[3], row[4])


def _first_events(db: Session, workspace_id: int) -> dict[str, tuple[str, datetime]]:
    """First event ever per subject: (event_type, occurred_at), all history."""
    stmt = (
        select(
            Event.event_type,
            Event.occurred_at,
            Event.customer_id,
            Event.account_id,
            Event.subject_ref,
        )
        .where(Event.workspace_id == workspace_id)
        .order_by(Event.occurred_at)
    )
    first: dict[str, tuple[str, datetime]] = {}
    for event_type, occurred_at, customer_id, account_id, subject_ref in db.execute(stmt):
        key = _subject(customer_id, account_id, subject_ref)
        if key is not None and key not in first:
            first[key] = (event_type, occurred_at)
    return first


def _total_subjects(db: Session, workspace_id: int, model: BusinessModel) -> int:
    if model is BusinessModel.B2C:
        stmt = select(func.count(Customer.id)).where(Customer.workspace_id == workspace_id)
    else:
        stmt = select(func.count(Account.id)).where(
            Account.workspace_id == workspace_id,
            Account.status != AccountStatus.PROSPECT,
        )
    return int(db.execute(stmt).scalar() or 0)


def _rate(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


# --------------------------------------------------------------------------- #
# Endpoints
# --------------------------------------------------------------------------- #


@router.get("/{workspace_id}/engagement", response_model=EngagementOut)
def engagement(
    ctx: ReadAccess,
    db: DbSession,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
) -> EngagementOut:
    """DAU/WAU/MAU, stickiness, engagement rate and signup activation."""
    model = _model(ctx)
    start, end = _resolve_range(date_from, date_to)

    rows = _events(db, ctx.workspace_id, start, end)
    by_day: dict[date, set[str]] = defaultdict(set)
    active: set[str] = set()
    for row in rows:
        key = _key(row)
        if key is None:
            continue
        active.add(key)
        by_day[row[1].date()].add(key)

    days = (end - start).days + 1
    daily_counts = [len(by_day.get(start + timedelta(days=i), set())) for i in range(days)]
    raw_avg = sum(daily_counts) / days if days else 0.0
    avg_dau = round(raw_avg, 4)
    peak_dau = max(daily_counts) if daily_counts else 0

    wau = len({k for d, ks in by_day.items() if d > end - timedelta(days=7) for k in ks})
    mau = len({k for d, ks in by_day.items() if d > end - timedelta(days=30) for k in ks})

    # Activation: first event ever was `signup`, then something happened after.
    firsts = _first_events(db, ctx.workspace_id)
    signup_subjects = sum(1 for t, _at in firsts.values() if t == "signup")
    later: dict[str, int] = defaultdict(int)
    for _event_type, occurred_at, customer_id, account_id, subject_ref in db.execute(
        select(
            Event.event_type,
            Event.occurred_at,
            Event.customer_id,
            Event.account_id,
            Event.subject_ref,
        ).where(Event.workspace_id == ctx.workspace_id)
    ):
        key = _subject(customer_id, account_id, subject_ref)
        if key is None:
            continue
        first = firsts.get(key)
        if first is not None and occurred_at > first[1]:
            later[key] += 1
    activated = sum(
        1
        for key, (event_type, _at) in firsts.items()
        if event_type == "signup" and later[key] > 0
    )

    total = _total_subjects(db, ctx.workspace_id, model)
    return EngagementOut(
        range={"from": start.isoformat(), "to": end.isoformat()},
        events=len(rows),
        active_subjects=len(active),
        total_subjects=total,
        avg_dau=avg_dau,
        peak_dau=peak_dau,
        wau=wau,
        mau=mau,
        stickiness=round(raw_avg / mau, 4) if mau else None,
        engagement_rate=_rate(len(active), total),
        signup_subjects=signup_subjects,
        activated_subjects=activated,
        activation_rate=_rate(activated, signup_subjects),
    )


def _parse_steps(raw: str | None, model: BusinessModel) -> list[str]:
    if raw is None:
        return list(DEFAULT_STEPS[model])
    steps = [part.strip() for part in raw.split(",") if part.strip()]
    if not 2 <= len(steps) <= 8:
        raise HTTPException(
            status_code=422,
            detail="A funnel needs between 2 and 8 steps, e.g. "
            "'page_view,add_to_cart,purchase'.",
        )
    if len(set(steps)) != len(steps):
        raise HTTPException(
            status_code=422, detail="Funnel steps must be distinct event types."
        )
    return steps


@router.get("/{workspace_id}/funnel", response_model=FunnelOut)
def funnel(
    ctx: ReadAccess,
    db: DbSession,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    steps: Annotated[
        str | None,
        Query(description="Comma-separated event types in order (2–8); model default if omitted"),
    ] = None,
) -> FunnelOut:
    """Ordered conversion funnel: a subject passes step k only after step k−1."""
    model = _model(ctx)
    start, end = _resolve_range(date_from, date_to)
    ordered_steps = _parse_steps(steps, model)

    rows = _events(db, ctx.workspace_id, start, end)
    first_seen: dict[str, dict[str, datetime]] = defaultdict(dict)
    for row in rows:
        key = _key(row)
        if key is None:
            continue
        event_type, occurred_at = row[0], row[1]
        if event_type in ordered_steps and event_type not in first_seen[key]:
            first_seen[key][event_type] = occurred_at

    counts = [0] * len(ordered_steps)
    for seen in first_seen.values():
        previous: datetime | None = None
        for index, step in enumerate(ordered_steps):
            moment = seen.get(step)
            if moment is None or (previous is not None and moment < previous):
                break
            counts[index] += 1
            previous = moment

    step_models: list[FunnelStepOut] = []
    for index, step in enumerate(ordered_steps):
        previous_count = counts[index - 1] if index else counts[0]
        step_models.append(
            FunnelStepOut(
                key=step,
                subjects=counts[index],
                conversion=_rate(counts[index], previous_count),
                overall=_rate(counts[index], counts[0]),
            )
        )
    return FunnelOut(
        range={"from": start.isoformat(), "to": end.isoformat()},
        steps=step_models,
    )


@router.get("/{workspace_id}/feature-adoption", response_model=FeatureAdoptionOut)
def feature_adoption(
    ctx: ReadAccess,
    db: DbSession,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> FeatureAdoptionOut:
    """Feature usage per feature, with adoption = using accounts ÷ accounts."""
    if _model(ctx) is not BusinessModel.B2B:
        raise HTTPException(
            status_code=404, detail="Feature adoption exists only in a B2B workspace"
        )
    start, end = _resolve_range(date_from, date_to)

    usage_rows = db.execute(
        select(
            Feature.key,
            Feature.name,
            func.count(func.distinct(FeatureEvent.account_id)),
            func.coalesce(func.sum(FeatureEvent.usage_count), 0),
        )
        .select_from(FeatureEvent)
        .join(Feature, FeatureEvent.feature_id == Feature.id)
        .where(
            FeatureEvent.workspace_id == ctx.workspace_id,
            *_dt_span(FeatureEvent.occurred_at, start, end),
        )
        .group_by(Feature.id)
        .order_by(func.sum(FeatureEvent.usage_count).desc())
        .limit(limit)
    ).all()

    # Features with no usage in the range still belong in the report.
    known = {row[0] for row in usage_rows}
    unused = db.execute(
        select(Feature.key, Feature.name)
        .where(Feature.workspace_id == ctx.workspace_id, Feature.key.notin_(known))
        .order_by(Feature.name)
    ).all()

    total = _total_subjects(db, ctx.workspace_id, BusinessModel.B2B)
    features = [
        FeatureUsageOut(
            key=str(key),
            name=str(name),
            accounts=int(accounts),
            usage=int(usage),
            adoption_rate=_rate(int(accounts), total),
        )
        for key, name, accounts, usage in usage_rows
    ] + [
        FeatureUsageOut(key=str(key), name=str(name), accounts=0, usage=0, adoption_rate=0.0)
        for key, name in unused
    ]
    return FeatureAdoptionOut(
        range={"from": start.isoformat(), "to": end.isoformat()},
        total_accounts=total,
        features=features,
    )


@router.get("/{workspace_id}/retention", response_model=ProductRetentionOut)
def retention(
    ctx: ReadAccess,
    db: DbSession,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
) -> ProductRetentionOut:
    """Weekly first-event cohorts plus session statistics.

    A subject joins the cohort of the ISO week containing their **first
    event ever**; they are active at offset k when they sent any event in
    range during cohort-week + k.
    """
    start, end = _resolve_range(date_from, date_to)
    rows = _events(db, ctx.workspace_id, start, end)

    weeks = make_buckets(start, end, "week")

    def week_index(day: date) -> int:
        for index, bucket in enumerate(weeks):
            if bucket.start <= day < bucket.end:
                return index
        return -1  # activity before the first partial week's Monday

    activity: dict[str, set[int]] = defaultdict(set)
    session_ids: set[str] = set()
    events_with_session = 0
    for row in rows:
        key = _key(row)
        if key is not None:
            index = week_index(row[1].date())
            if index >= 0:
                activity[key].add(index)
        session = row[5]
        if session:
            session_ids.add(session)
            events_with_session += 1

    firsts = _first_events(db, ctx.workspace_id)
    cohorts: dict[int, list[str]] = defaultdict(list)
    for key, (_event_type, occurred_at) in firsts.items():
        index = week_index(occurred_at.date())
        if index >= 0 and key in activity:
            cohorts[index].append(key)

    retention_rows = []
    for cohort_index in sorted(cohorts):
        members = cohorts[cohort_index]
        size = len(members)
        periods: list[CohortCellOut] = []
        for offset in range(len(weeks) - cohort_index):
            week = cohort_index + offset
            active = sum(1 for key in members if week in activity[key])
            periods.append(
                CohortCellOut(
                    offset=offset,
                    active=active,
                    retention=round(active / size, 4) if size else 0.0,
                )
            )
        retention_rows.append(
            CohortRowOut(
                cohort=weeks[cohort_index].label,
                size=size,
                periods=periods,
            )
        )

    active_subjects = len(activity)
    sessions = len(session_ids)
    return ProductRetentionOut(
        range={"from": start.isoformat(), "to": end.isoformat()},
        sessions=SessionStatsOut(
            sessions=sessions,
            events_per_session=_rate(events_with_session, sessions),
            sessions_per_subject=_rate(sessions, active_subjects),
        ),
        retention=retention_rows,
    )
