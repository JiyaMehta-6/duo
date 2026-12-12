"""Decision Intelligence: rule scans, recommendation lifecycle, outcomes.

Everything here is deterministic and local (ADR-024):

- **Scan** runs the four published rules over the range and creates one
  recommendation per finding. Scanning is idempotent: a rule whose
  recommendation is still open is skipped, never duplicated.
- **Lifecycle** moves `detected → reviewed → accepted → implemented`; any
  other jump is refused with 422 and the allowed list. `rejected` is
  reachable from any pre-implementation state, and terminal states say so.
- **Outcomes** are recorded only after implementation —
  `implemented → outcome_measured` happens *exclusively* through an outcome
  record, so a "measured" state can never be claimed without a measurement.
- **Summary** reports usefulness only over explicitly rated outcomes;
  unrated ones are excluded, never assumed to be useful.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import DbSession, WorkspaceContext, require_permission
from app.api.v1.analytics import (
    ReadAccess,
    _granularity,
    _metric_or_404,
    _model,
    _resolve_range,
)
from app.api.v1.predictive import _default_metric
from app.models.base import utcnow
from app.models.decisions import Recommendation, RecommendationOutcome
from app.models.enums import Priority, RecommendationStatus
from app.schemas.decisions import (
    DecisionSummaryOut,
    OutcomeIn,
    OutcomeOut,
    RecommendationListOut,
    RecommendationOut,
    RecommendationPatchIn,
    RuleEvidenceOut,
    ScanOut,
    SupportingMetricOut,
)
from app.services.rules import (
    TRANSITIONS,
    evaluated_rules,
    persist,
    scan,
)

router = APIRouter(prefix="/workspaces", tags=["decisions"])

WriteAccess = Annotated[WorkspaceContext, Depends(require_permission("data:write"))]


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _rec_or_404(db: Session, workspace_id: int, rec_id: int) -> Recommendation:
    row = db.execute(
        select(Recommendation).where(
            Recommendation.id == rec_id, Recommendation.workspace_id == workspace_id
        )
    ).scalars().first()
    if row is None:
        # Cross-workspace ids are 404, never 403 (ADR-006).
        raise HTTPException(
            status_code=404, detail=f"Recommendation #{rec_id} does not exist in this workspace."
        )
    return row


def _outcome_out(outcome: RecommendationOutcome) -> OutcomeOut:
    delta: float | None = None
    if outcome.metric_before is not None and outcome.metric_after is not None:
        delta = round(outcome.metric_after - outcome.metric_before, 4)
    return OutcomeOut(
        id=outcome.id,
        was_useful=outcome.was_useful,
        metric_name=outcome.metric_name,
        metric_before=outcome.metric_before,
        metric_after=outcome.metric_after,
        delta=delta,
        notes=outcome.notes,
        measured_at=outcome.measured_at.isoformat(),
    )


def _metric_out(metric: dict[str, Any]) -> SupportingMetricOut:
    return SupportingMetricOut(
        name=str(metric.get("name", "")),
        value=metric.get("value"),
        reference=metric.get("reference"),
        change=metric.get("change"),
        note=str(metric.get("note", "")),
    )


def _rec_out(rec: Recommendation) -> RecommendationOut:
    evidence = rec.evidence or {}
    status = str(rec.status)
    return RecommendationOut(
        id=rec.id,
        title=rec.title,
        problem_detected=rec.problem_detected,
        supporting_metrics=[
            _metric_out(metric) for metric in (rec.supporting_metrics or [])
        ],
        evidence=RuleEvidenceOut(
            rule=str(evidence.get("rule") or "manual"),
            metric=evidence.get("metric"),
            range=evidence.get("range") or {},
            facts=evidence.get("facts") or {},
        ),
        impact_estimate=rec.impact_estimate,
        confidence=rec.confidence,
        suggested_action=rec.suggested_action,
        priority=str(rec.priority),
        source_module=rec.source_module,
        status=status,
        detected_at=rec.detected_at.isoformat(),
        resolved_at=rec.resolved_at.isoformat() if rec.resolved_at else None,
        outcomes=[
            _outcome_out(outcome)
            for outcome in sorted(rec.outcomes, key=lambda item: (item.measured_at, item.id))
        ],
        allowed_transitions=list(TRANSITIONS.get(status, ())),
    )


def _count_by(db: Session, workspace_id: int, column: Any) -> dict[str, int]:
    rows = db.execute(
        select(column, func.count(Recommendation.id))
        .where(Recommendation.workspace_id == workspace_id)
        .group_by(column)
    ).all()
    return {str(key): int(count) for key, count in rows}


def _status_map(counts: dict[str, int], enum_type: Any) -> dict[str, int]:
    """Every enum value present, zero-filled, in declaration order."""
    return {str(value): counts.get(str(value), 0) for value in enum_type}


# --------------------------------------------------------------------------- #
# Scan: run the rules and persist their findings
# --------------------------------------------------------------------------- #


@router.post("/{workspace_id}/decisions/scan", response_model=ScanOut)
def scan_rules(
    ctx: WriteAccess,
    db: DbSession,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
) -> ScanOut:
    """Run every rule for this workspace's model over the range (default: last
    90 days) and create a recommendation per new finding.

    Idempotent by design: a rule with an open recommendation is counted as
    skipped instead of duplicated (ADR-024)."""
    model = _model(ctx)
    key = _default_metric(model)
    definition = _metric_or_404(key, model)  # wrong-model metric = 404 (ADR-013)
    start, end = _resolve_range(date_from, date_to)
    granularity = _granularity(start, end, None)

    findings = scan(
        db,
        ctx.workspace_id,
        model=model,
        metric=key,
        metric_label=definition.label,
        start=start,
        end=end,
        granularity=granularity,
    )
    created, skipped = persist(db, ctx.workspace_id, findings)
    rules = list(evaluated_rules(model))
    return ScanOut(
        created=[_rec_out(rec) for rec in created],
        created_count=len(created),
        skipped_count=skipped,
        rules=rules,
        note=(
            f"Evaluated {', '.join(rules)} over {start.isoformat()} – {end.isoformat()}. "
            "A rule with an open recommendation is skipped, so re-scanning never "
            "duplicates advice."
        ),
    )


# --------------------------------------------------------------------------- #
# Recommendations: list, detail, lifecycle
# --------------------------------------------------------------------------- #


@router.get("/{workspace_id}/decisions/recommendations", response_model=RecommendationListOut)
def list_recommendations(
    ctx: ReadAccess,
    db: DbSession,
    status: str | None = None,
    priority: str | None = None,
) -> RecommendationListOut:
    """Every recommendation in the workspace, newest first, with workspace-wide
    status and priority counts for the filter chips."""
    valid_statuses = {str(value) for value in RecommendationStatus}
    if status is not None and status not in valid_statuses:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown status '{status}'. Valid: {', '.join(sorted(valid_statuses))}.",
        )
    valid_priorities = {str(value) for value in Priority}
    if priority is not None and priority not in valid_priorities:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown priority '{priority}'. Valid: {', '.join(sorted(valid_priorities))}.",
        )

    stmt = (
        select(Recommendation)
        .where(Recommendation.workspace_id == ctx.workspace_id)
        .options(selectinload(Recommendation.outcomes))
    )
    if status is not None:
        stmt = stmt.where(Recommendation.status == status)
    if priority is not None:
        stmt = stmt.where(Recommendation.priority == priority)
    rows = (
        db.execute(
            stmt.order_by(Recommendation.detected_at.desc(), Recommendation.id.desc())
        )
        .scalars()
        .all()
    )
    return RecommendationListOut(
        items=[_rec_out(row) for row in rows],
        total=len(rows),
        statuses=_status_map(
            _count_by(db, ctx.workspace_id, Recommendation.status), RecommendationStatus
        ),
        priorities=_status_map(_count_by(db, ctx.workspace_id, Recommendation.priority), Priority),
        note="Newest first; status and priority counts are workspace-wide, not filtered.",
    )


@router.get("/{workspace_id}/decisions/summary", response_model=DecisionSummaryOut)
def decision_summary(ctx: ReadAccess, db: DbSession) -> DecisionSummaryOut:
    """Lifecycle and outcome statistics for the workspace.

    `usefulness_rate` covers only explicitly rated outcomes; unrated ones are
    excluded from the denominator instead of being counted as useful."""
    workspace_id = ctx.workspace_id
    total = int(
        db.execute(
            select(func.count(Recommendation.id)).where(
                Recommendation.workspace_id == workspace_id
            )
        ).scalar_one()
    )
    outcome_rows = db.execute(
        select(
            RecommendationOutcome.was_useful,
            RecommendationOutcome.metric_before,
            RecommendationOutcome.metric_after,
        )
        .join(Recommendation, Recommendation.id == RecommendationOutcome.recommendation_id)
        .where(Recommendation.workspace_id == workspace_id)
    ).all()
    rated = [row for row in outcome_rows if row[0] is not None]
    useful = sum(1 for row in rated if row[0])
    deltas = [
        float(row[2]) - float(row[1])
        for row in outcome_rows
        if row[1] is not None and row[2] is not None
    ]
    return DecisionSummaryOut(
        total=total,
        statuses=_status_map(
            _count_by(db, workspace_id, Recommendation.status), RecommendationStatus
        ),
        priorities=_status_map(_count_by(db, workspace_id, Recommendation.priority), Priority),
        outcomes_recorded=len(outcome_rows),
        rated=len(rated),
        useful=useful,
        usefulness_rate=round(useful / len(rated), 4) if rated else None,
        avg_metric_delta=round(sum(deltas) / len(deltas), 4) if deltas else None,
        note=(
            "usefulness_rate counts only outcomes explicitly rated was_useful "
            "(unrated outcomes are excluded, never assumed); avg_metric_delta is the "
            "mean of after − before where both values were recorded."
        ),
    )


@router.get(
    "/{workspace_id}/decisions/recommendations/{rec_id}", response_model=RecommendationOut
)
def recommendation_detail(ctx: ReadAccess, db: DbSession, rec_id: int) -> RecommendationOut:
    """One recommendation with its evidence, outcomes and current transitions."""
    return _rec_out(_rec_or_404(db, ctx.workspace_id, rec_id))


@router.patch(
    "/{workspace_id}/decisions/recommendations/{rec_id}", response_model=RecommendationOut
)
def update_status(
    ctx: WriteAccess,
    db: DbSession,
    rec_id: int,
    body: RecommendationPatchIn,
) -> RecommendationOut:
    """Move a recommendation along its lifecycle, refusing any jump the rules
    do not allow (422 lists what is allowed)."""
    rec = _rec_or_404(db, ctx.workspace_id, rec_id)
    current = str(rec.status)
    target = str(body.status)
    allowed = TRANSITIONS.get(current, ())

    if target == current:
        raise HTTPException(
            status_code=422, detail=f"Recommendation #{rec.id} is already '{current}'."
        )
    if not allowed:
        if current == "implemented":
            raise HTTPException(
                status_code=422,
                detail=(
                    "'implemented' advances only by recording an outcome: POST "
                    f"/workspaces/{ctx.workspace_id}/decisions/recommendations/"
                    f"{rec.id}/outcomes."
                ),
            )
        raise HTTPException(
            status_code=422,
            detail=f"'{current}' is a terminal state — no transitions are allowed.",
        )
    if target not in allowed:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Invalid transition '{current}' → '{target}'. "
                f"Allowed: {', '.join(allowed)}."
            ),
        )

    rec.status = RecommendationStatus(target)
    if target in ("rejected", "outcome_measured"):
        rec.resolved_at = utcnow()
    db.commit()
    return _rec_out(rec)


# --------------------------------------------------------------------------- #
# Outcomes
# --------------------------------------------------------------------------- #


@router.post(
    "/{workspace_id}/decisions/recommendations/{rec_id}/outcomes",
    status_code=201,
    response_model=RecommendationOut,
)
def record_outcome(
    ctx: WriteAccess,
    db: DbSession,
    rec_id: int,
    body: OutcomeIn,
) -> RecommendationOut:
    """Record what happened after acting on a recommendation and move it to
    `outcome_measured` — the only way to reach that state (ADR-024)."""
    rec = _rec_or_404(db, ctx.workspace_id, rec_id)
    current = str(rec.status)
    if current not in ("implemented", "outcome_measured"):
        raise HTTPException(
            status_code=422,
            detail=(
                f"Record an outcome once the recommendation is implemented "
                f"(status '{current}' has nothing measured yet). Allowed: "
                "implemented, outcome_measured."
            ),
        )
    if (body.metric_before is None) != (body.metric_after is None):
        raise HTTPException(
            status_code=422,
            detail="Provide metric_before and metric_after together, or neither.",
        )

    db.add(
        RecommendationOutcome(
            recommendation_id=rec.id,
            was_useful=body.was_useful,
            metric_name=body.metric_name,
            metric_before=body.metric_before,
            metric_after=body.metric_after,
            notes=body.notes,
        )
    )
    rec.status = RecommendationStatus.OUTCOME_MEASURED
    if rec.resolved_at is None:
        rec.resolved_at = utcnow()
    db.commit()
    db.refresh(rec)
    return _rec_out(rec)


__all__ = ["router"]
