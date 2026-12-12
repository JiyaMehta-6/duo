"""Product Management Studio: backlog, RICE, roadmap, releases, experiments.

Everything is computed from stored rows with the calculation visible
(ADR-023):

- **RICE** scores are recomputed server-side on every write by
  `app.services.scoring.rice`, so the stored score always equals
  `(reach x impact x confidence) / effort` — bad inputs are refused with 422,
  never silently defaulted.
- **Evidence**: each backlog item says where its priority came from. A
  `manual` source is labelled an assumption; `analytics` / `decision` /
  `market` refs are resolved against the metric registry, the recommendation
  table and the tracked/competitor feature keys, and an unresolvable ref is
  reported as unresolved rather than dressed up as proof.
- **Release tracking** measures post-release usage from `feature_events` inside
  the window `[max(released_on, from), to]`. Items without a tracked
  `feature_key` report `usage: null` with an honest note — no invented zeros.
- **Experiments** compute lift and a local two-proportion z-test
  (p = erfc(|z|/sqrt(2))) from stored sample sizes and rates; an arm with no
  sample gets `p_value: null`.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, TypedDict

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import DbSession, WorkspaceContext, require_permission
from app.api.v1.analytics import ReadAccess, _model, _resolve_range
from app.api.v1.product import _rate, _total_subjects
from app.models.decisions import Recommendation
from app.models.enums import ExperimentStatus
from app.models.events import Feature, FeatureEvent
from app.models.product import (
    Experiment,
    ExperimentResult,
    FeatureRequest,
    ProductRoadmap,
    UserStory,
)
from app.schemas.studio import (
    BacklogListOut,
    EvidenceOut,
    ExperimentIn,
    ExperimentOut,
    ExperimentResultOut,
    ExperimentsListOut,
    FeatureIn,
    FeatureOut,
    FeaturePatch,
    MatrixOut,
    MatrixPointOut,
    MilestoneIn,
    MilestoneOut,
    MilestonePatch,
    ReleaseOut,
    ReleasesListOut,
    ReleaseUsageOut,
    RiceOut,
    RoadmapListOut,
    StoryIn,
    StoryOut,
    StoryPatch,
    VariantResultIn,
)
from app.services.analytics.registry import get_metric
from app.services.scoring import RICE_FORMULA, InvalidScore, quadrant, rice, two_proportion_z_test

router = APIRouter(prefix="/workspaces", tags=["studio"])

WriteAccess = Annotated[WorkspaceContext, Depends(require_permission("data:write"))]

STAGES = ("idea", "planned", "in_progress", "released", "retired")

EVIDENCE_NOTES = {
    "manual": "Manual assumption — not linked to measured evidence.",
    "analytics": "Linked to a metric in the shared registry.",
    "decision": "Linked to a Decision Intelligence recommendation.",
    "market": "Linked to Market Intelligence feature evidence.",
}


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _feature_or_404(db: Session, ws: int, feature_id: int) -> FeatureRequest:
    row = db.execute(
        select(FeatureRequest).where(
            FeatureRequest.id == feature_id, FeatureRequest.workspace_id == ws
        )
    ).scalars().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Feature request not found")
    return row


def _milestone_or_404(db: Session, ws: int, milestone_id: int) -> ProductRoadmap:
    row = db.execute(
        select(ProductRoadmap).where(
            ProductRoadmap.id == milestone_id, ProductRoadmap.workspace_id == ws
        )
    ).scalars().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Roadmap milestone not found")
    return row


class EvidenceCache(TypedDict):
    """Pre-fetched workspace lookups so a list resolves evidence in memory."""

    recommendations: dict[int, str]
    tracked: dict[str, str]
    rival: set[str]


def _evidence_cache(db: Session, ws: int) -> EvidenceCache:
    """Workspace lookups for evidence resolution, fetched once per list.

    Without this a backlog of N decision/market items issues N+1 queries
    (Phase 11); with it the cost is a constant 3 queries at any N.
    """
    from app.models.market import Competitor, CompetitorProduct

    recommendations = {
        int(rid): title
        for rid, title in db.execute(
            select(Recommendation.id, Recommendation.title).where(
                Recommendation.workspace_id == ws
            )
        ).all()
    }
    tracked = dict(
        db.execute(
            select(Feature.key, Feature.name).where(Feature.workspace_id == ws)
        ).all()
    )
    rival: set[str] = set()
    for (features,) in db.execute(
        select(CompetitorProduct.features)
        .join(Competitor, CompetitorProduct.competitor_id == Competitor.id)
        .where(Competitor.workspace_id == ws)
    ).all():
        rival.update(key for key, offered in (features or {}).items() if offered)
    return {"recommendations": recommendations, "tracked": tracked, "rival": rival}


def _evidence(
    db: Session,
    ws: int,
    source: str,
    ref: str,
    cache: EvidenceCache | None = None,
) -> EvidenceOut:
    """Resolve a backlog item's evidence ref, or say plainly that it does not."""
    if source == "manual" or not ref:
        return EvidenceOut(
            source=source,  # type: ignore[arg-type]
            ref=ref,
            resolved=False,
            label=None,
            note=EVIDENCE_NOTES["manual"] if source == "manual" else "No evidence ref given.",
        )

    label: str | None = None
    if source == "analytics":
        metric = get_metric(ref)
        if metric is not None:
            label = f"Metric: {metric.label} ({metric.unit})"
    elif source in ("decision", "market"):
        if cache is None:
            cache = _evidence_cache(db, ws)
        if source == "decision":
            if ref.isdigit():
                title = cache["recommendations"].get(int(ref))
                if title is not None:
                    label = f"Recommendation: {title}"
        else:
            name = cache["tracked"].get(ref)
            if name is not None:
                label = f"Tracked feature: {name}"
            elif ref in cache["rival"]:
                # Competitor feature matrix: is any rival shipping this key?
                label = f"Competitor feature: {ref} (offered by rivals)"

    return EvidenceOut(
        source=source,  # type: ignore[arg-type]
        ref=ref,
        resolved=label is not None,
        label=label,
        note=EVIDENCE_NOTES[source] if label is not None else f"Could not resolve '{ref}' as {source} evidence.",
    )


def _rice_out(item: FeatureRequest) -> RiceOut:
    return RiceOut(
        reach=item.reach,
        impact=item.impact,
        confidence=item.confidence,
        effort=item.effort,
        score=item.rice_score,
        formula=RICE_FORMULA,
    )


def _story_out(story: UserStory) -> StoryOut:
    return StoryOut(
        id=story.id,
        feature_request_id=story.feature_request_id,
        title=story.title,
        description=story.description,
        acceptance_criteria=list(story.acceptance_criteria or []),
        status=str(story.status),
    )


def _feature_out(
    db: Session,
    item: FeatureRequest,
    milestone_names: dict[int, str],
    cache: EvidenceCache | None = None,
) -> FeatureOut:
    return FeatureOut(
        id=item.id,
        title=item.title,
        description=item.description,
        source=item.source,
        evidence=_evidence(db, item.workspace_id, item.source, item.evidence_ref, cache),
        status=item.status,
        priority=item.priority,
        stage=str(item.stage),
        rice=_rice_out(item),
        roadmap_id=item.roadmap_id,
        roadmap_name=milestone_names.get(item.roadmap_id) if item.roadmap_id else None,
        feature_key=item.feature_key,
        released_on=item.released_on.isoformat() if item.released_on else None,
        stories=[_story_out(story) for story in sorted(item.user_stories, key=lambda s: s.id)],
        created_at=item.created_at.isoformat(),
    )


def _apply_rice(item: FeatureRequest) -> None:
    """Recompute the stored score from the stored inputs (never hand-edited)."""
    try:
        item.rice_score = rice(item.reach, item.impact, item.confidence, item.effort)
    except InvalidScore as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _check_criteria(criteria: list[str]) -> list[str]:
    cleaned = [c.strip() for c in criteria if c.strip()]
    if not cleaned:
        raise HTTPException(
            status_code=422,
            detail="Acceptance criteria must contain at least one non-blank line.",
        )
    return cleaned


# --------------------------------------------------------------------------- #
# Backlog
# --------------------------------------------------------------------------- #


@router.get("/{workspace_id}/backlog", response_model=BacklogListOut)
def backlog(
    ctx: ReadAccess,
    db: DbSession,
    stage: str | None = None,
    source: str | None = None,
    roadmap_id: int | None = None,
) -> BacklogListOut:
    """Every backlog item with its stories, RICE breakdown and evidence."""
    stmt = (
        select(FeatureRequest)
        .where(FeatureRequest.workspace_id == ctx.workspace_id)
        .options(selectinload(FeatureRequest.user_stories))
    )
    if stage is not None:
        if stage not in STAGES:
            raise HTTPException(status_code=422, detail=f"Unknown stage '{stage}'.")
        stmt = stmt.where(FeatureRequest.stage == stage)
    if source is not None:
        stmt = stmt.where(FeatureRequest.source == source)
    if roadmap_id is not None:
        stmt = stmt.where(FeatureRequest.roadmap_id == roadmap_id)
    rows = (
        db.execute(stmt.order_by(FeatureRequest.rice_score.desc(), FeatureRequest.id))
        .scalars()
        .all()
    )
    names = {
        row.id: row.name
        for row in db.execute(
            select(ProductRoadmap).where(ProductRoadmap.workspace_id == ctx.workspace_id)
        ).scalars()
    }
    stages = dict.fromkeys(STAGES, 0)
    for row in rows:
        stages[str(row.stage)] = stages.get(str(row.stage), 0) + 1
    # Resolve every item's evidence from one shared cache instead of querying
    # per row (Phase 11: constant query count at any backlog size).
    needs_evidence = any(
        row.source in ("decision", "market") and row.evidence_ref for row in rows
    )
    cache = _evidence_cache(db, ctx.workspace_id) if needs_evidence else None
    return BacklogListOut(
        items=[_feature_out(db, row, names, cache) for row in rows],
        total=len(rows),
        stages=stages,
        formula=RICE_FORMULA,
    )


@router.get("/{workspace_id}/backlog/{feature_id}", response_model=FeatureOut)
def feature_detail(ctx: ReadAccess, db: DbSession, feature_id: int) -> FeatureOut:
    item = _feature_or_404(db, ctx.workspace_id, feature_id)
    names: dict[int, str] = {}
    if item.roadmap_id:
        milestone = _milestone_or_404(db, ctx.workspace_id, item.roadmap_id)
        names[milestone.id] = milestone.name
    return _feature_out(db, item, names)


@router.post("/{workspace_id}/backlog", status_code=201, response_model=FeatureOut)
def create_feature(ctx: WriteAccess, db: DbSession, body: FeatureIn) -> FeatureOut:
    """Create a backlog item; the RICE score is computed, never trusted."""
    names: dict[int, str] = {}
    if body.roadmap_id is not None:
        milestone = _milestone_or_404(db, ctx.workspace_id, body.roadmap_id)
        names[milestone.id] = milestone.name
    item = FeatureRequest(
        workspace_id=ctx.workspace_id,
        title=body.title,
        description=body.description,
        source=body.source,
        evidence_ref=body.evidence_ref,
        priority=body.priority,
        stage=body.stage,
        reach=body.reach,
        impact=body.impact,
        confidence=body.confidence,
        effort=body.effort,
        roadmap_id=body.roadmap_id,
        feature_key=body.feature_key,
        released_on=body.released_on,
        created_by_id=ctx.user_id,
    )
    _apply_rice(item)
    db.add(item)
    db.commit()
    db.refresh(item)
    return _feature_out(db, item, names)


@router.patch("/{workspace_id}/backlog/{feature_id}", response_model=FeatureOut)
def update_feature(
    ctx: WriteAccess, db: DbSession, feature_id: int, body: FeaturePatch
) -> FeatureOut:
    """Update a backlog item, recomputing RICE when any input changes."""
    item = _feature_or_404(db, ctx.workspace_id, feature_id)
    data = body.model_dump(exclude_unset=True)
    if "roadmap_id" in data and data["roadmap_id"] is not None:
        _milestone_or_404(db, ctx.workspace_id, int(data["roadmap_id"]))
    rice_changed = any(key in data for key in ("reach", "impact", "confidence", "effort"))
    for field, value in data.items():
        setattr(item, field, value)
    if rice_changed:
        _apply_rice(item)
    if item.stage == "released" and item.released_on is None:
        item.released_on = date.today()  # shipped today unless a date was given
    db.commit()
    db.refresh(item)
    names: dict[int, str] = {}
    if item.roadmap_id:
        milestone = _milestone_or_404(db, ctx.workspace_id, item.roadmap_id)
        names[milestone.id] = milestone.name
    return _feature_out(db, item, names)


# --------------------------------------------------------------------------- #
# User stories
# --------------------------------------------------------------------------- #


@router.post(
    "/{workspace_id}/backlog/{feature_id}/stories", status_code=201, response_model=StoryOut
)
def create_story(
    ctx: WriteAccess, db: DbSession, feature_id: int, body: StoryIn
) -> StoryOut:
    _feature_or_404(db, ctx.workspace_id, feature_id)
    story = UserStory(
        workspace_id=ctx.workspace_id,
        feature_request_id=feature_id,
        title=body.title,
        description=body.description,
        acceptance_criteria=_check_criteria(body.acceptance_criteria),
        status=body.status,
    )
    db.add(story)
    db.commit()
    db.refresh(story)
    return _story_out(story)


@router.patch("/{workspace_id}/stories/{story_id}", response_model=StoryOut)
def update_story(ctx: WriteAccess, db: DbSession, story_id: int, body: StoryPatch) -> StoryOut:
    story = db.execute(
        select(UserStory).where(
            UserStory.id == story_id, UserStory.workspace_id == ctx.workspace_id
        )
    ).scalars().first()
    if story is None:
        raise HTTPException(status_code=404, detail="User story not found")
    data = body.model_dump(exclude_unset=True)
    if "acceptance_criteria" in data and data["acceptance_criteria"] is not None:
        data["acceptance_criteria"] = _check_criteria(list(data["acceptance_criteria"]))
    for field, value in data.items():
        setattr(story, field, value)
    db.commit()
    db.refresh(story)
    return _story_out(story)


# --------------------------------------------------------------------------- #
# Roadmap milestones
# --------------------------------------------------------------------------- #


@router.get("/{workspace_id}/roadmap", response_model=RoadmapListOut)
def roadmap(ctx: ReadAccess, db: DbSession) -> RoadmapListOut:
    """Milestones with their linked features, plus the unassigned count."""
    milestones = (
        db.execute(
            select(ProductRoadmap)
            .where(ProductRoadmap.workspace_id == ctx.workspace_id)
            .order_by(ProductRoadmap.target_date.is_(None), ProductRoadmap.target_date)
        )
        .scalars()
        .all()
    )
    features = (
        db.execute(
            select(FeatureRequest)
            .where(FeatureRequest.workspace_id == ctx.workspace_id)
            .order_by(FeatureRequest.rice_score.desc())
        )
        .scalars()
        .all()
    )
    by_milestone: dict[int, list[FeatureRequest]] = {}
    unassigned = 0
    for item in features:
        if item.roadmap_id is None:
            unassigned += 1
        else:
            by_milestone.setdefault(item.roadmap_id, []).append(item)

    return RoadmapListOut(
        milestones=[
            MilestoneOut(
                id=m.id,
                name=m.name,
                description=m.description,
                status=str(m.status),
                target_date=m.target_date.isoformat() if m.target_date else None,
                feature_count=len(by_milestone.get(m.id, [])),
                total_rice=round(
                    sum(item.rice_score for item in by_milestone.get(m.id, [])), 4
                ),
                features=[
                    {
                        "id": item.id,
                        "title": item.title,
                        "stage": str(item.stage),
                        "rice_score": item.rice_score,
                    }
                    for item in by_milestone.get(m.id, [])
                ],
            )
            for m in milestones
        ],
        unassigned_features=unassigned,
    )


@router.post("/{workspace_id}/roadmap", status_code=201, response_model=MilestoneOut)
def create_milestone(ctx: WriteAccess, db: DbSession, body: MilestoneIn) -> MilestoneOut:
    milestone = ProductRoadmap(
        workspace_id=ctx.workspace_id,
        name=body.name,
        description=body.description,
        status=body.status,
        target_date=body.target_date,
    )
    db.add(milestone)
    db.commit()
    db.refresh(milestone)
    return MilestoneOut(
        id=milestone.id,
        name=milestone.name,
        description=milestone.description,
        status=str(milestone.status),
        target_date=milestone.target_date.isoformat() if milestone.target_date else None,
        feature_count=0,
        total_rice=0.0,
        features=[],
    )


@router.patch("/{workspace_id}/roadmap/{milestone_id}", response_model=MilestoneOut)
def update_milestone(
    ctx: WriteAccess, db: DbSession, milestone_id: int, body: MilestonePatch
) -> MilestoneOut:
    milestone = _milestone_or_404(db, ctx.workspace_id, milestone_id)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(milestone, field, value)
    db.commit()
    db.refresh(milestone)
    listed = roadmap(ctx, db)
    for out in listed.milestones:
        if out.id == milestone.id:
            return out
    raise HTTPException(status_code=404, detail="Roadmap milestone not found")  # pragma: no cover


# --------------------------------------------------------------------------- #
# Impact / effort matrix
# --------------------------------------------------------------------------- #


@router.get("/{workspace_id}/rice-matrix", response_model=MatrixOut)
def rice_matrix(ctx: ReadAccess, db: DbSession) -> MatrixOut:
    """Impact/effort scatter; quadrants split at the set's own medians."""
    rows = (
        db.execute(
            select(FeatureRequest)
            .where(
                FeatureRequest.workspace_id == ctx.workspace_id,
                FeatureRequest.stage.notin_(("retired",)),
            )
            .order_by(FeatureRequest.rice_score.desc())
        )
        .scalars()
        .all()
    )
    if not rows:
        return MatrixOut(
            points=[],
            median_effort=0.0,
            median_impact=0.0,
            note="No backlog items yet — add features to build the matrix.",
        )
    efforts = sorted(item.effort for item in rows)
    impacts = sorted(item.impact for item in rows)
    median_effort = float(efforts[len(efforts) // 2])
    median_impact = float(impacts[len(impacts) // 2])
    return MatrixOut(
        points=[
            MatrixPointOut(
                id=item.id,
                title=item.title,
                reach=item.reach,
                impact=item.impact,
                effort=item.effort,
                score=item.rice_score,
                stage=str(item.stage),
                quadrant=quadrant(item.effort, item.impact, median_effort, median_impact),
            )
            for item in rows
        ],
        median_effort=median_effort,
        median_impact=median_impact,
        note=(
            "Quadrants split at the median effort and median impact of the "
            "current backlog (quick win: low effort, high impact; big bet: "
            "high effort, high impact; fill-in / time-sink otherwise)."
        ),
    )


# --------------------------------------------------------------------------- #
# Release tracking
# --------------------------------------------------------------------------- #


@router.get("/{workspace_id}/releases", response_model=ReleasesListOut)
def releases(
    ctx: ReadAccess,
    db: DbSession,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
) -> ReleasesListOut:
    """Released features with post-release usage measured from `feature_events`.

    The monitoring window is `[max(released_on, from), to]`. A release without
    a tracked `feature_key` reports `usage: null` — the absence of tracking is
    stated, never filled with zeros.
    """
    start, end = _resolve_range(date_from, date_to)
    rows = (
        db.execute(
            select(FeatureRequest)
            .where(
                FeatureRequest.workspace_id == ctx.workspace_id,
                FeatureRequest.stage == "released",
            )
            .order_by(FeatureRequest.released_on.is_(None), FeatureRequest.released_on.desc())
        )
        .scalars()
        .all()
    )
    model = _model(ctx)
    total_subjects = _total_subjects(db, ctx.workspace_id, model)

    out: list[ReleaseOut] = []
    for item in rows:
        if not item.feature_key or item.released_on is None:
            out.append(
                ReleaseOut(
                    feature_request_id=item.id,
                    title=item.title,
                    stage=str(item.stage),
                    feature_key=item.feature_key,
                    released_on=item.released_on.isoformat() if item.released_on else None,
                    usage=None,
                    note=(
                        "Not tracked: link a feature_key and released_on to "
                        "measure post-release usage."
                    ),
                )
            )
            continue

        window_from = max(item.released_on, start)
        usage = db.execute(
            select(
                func.count(
                    func.distinct(
                        func.coalesce(FeatureEvent.account_id, FeatureEvent.customer_id)
                    )
                ),
                func.coalesce(func.sum(FeatureEvent.usage_count), 0),
            )
            .select_from(FeatureEvent)
            .join(Feature, FeatureEvent.feature_id == Feature.id)
            .where(
                FeatureEvent.workspace_id == ctx.workspace_id,
                Feature.key == item.feature_key,
                FeatureEvent.occurred_at >= datetime.combine(window_from, datetime.min.time()),
                FeatureEvent.occurred_at
                <= datetime.combine(end, datetime.max.time()),
            )
        ).one()
        users, usage_count = int(usage[0]), int(usage[1])
        out.append(
            ReleaseOut(
                feature_request_id=item.id,
                title=item.title,
                stage=str(item.stage),
                feature_key=item.feature_key,
                released_on=item.released_on.isoformat(),
                usage=ReleaseUsageOut(
                    users=users,
                    usage=usage_count,
                    adoption_rate=_rate(users, total_subjects),
                    window_from=window_from.isoformat(),
                    window_to=end.isoformat(),
                ),
                note="Usage measured from feature_events since release.",
            )
        )

    return ReleasesListOut(
        range={"from": start.isoformat(), "to": end.isoformat()},
        releases=out,
        note=(
            f"Adoption = distinct subjects using the feature ÷ {total_subjects} "
            "active subjects in the workspace."
        ),
    )


# --------------------------------------------------------------------------- #
# Experiments (local two-proportion z-test)
# --------------------------------------------------------------------------- #


def _result_out(result: ExperimentResult, is_control: bool) -> ExperimentResultOut:
    if is_control:
        return ExperimentResultOut(
            id=result.id,
            variant=result.variant,
            sample_size=result.sample_size,
            metric_value=result.metric_value,
            conversion_rate=result.conversion_rate,
            lift=0.0,
            p_value=None,
            is_significant=False,
            recorded_at=result.recorded_at.isoformat(),
        )
    return ExperimentResultOut(
        id=result.id,
        variant=result.variant,
        sample_size=result.sample_size,
        metric_value=result.metric_value,
        conversion_rate=result.conversion_rate,
        lift=result.lift,
        p_value=result.p_value,
        is_significant=result.is_significant,
        recorded_at=result.recorded_at.isoformat(),
    )


def _experiment_out(exp: Experiment, control: ExperimentResult | None) -> ExperimentOut:
    results = sorted(exp.results, key=lambda r: r.id)
    return ExperimentOut(
        id=exp.id,
        name=exp.name,
        hypothesis=exp.hypothesis,
        primary_metric=exp.primary_metric,
        status=str(exp.status),
        started_on=exp.started_on.isoformat() if exp.started_on else None,
        ended_on=exp.ended_on.isoformat() if exp.ended_on else None,
        feature_request_id=exp.feature_request_id,
        results=[_result_out(r, control is not None and r.id == control.id) for r in results],
        note=(
            "Lift and p-value are computed locally (two-proportion z-test, "
            "p < 0.05 significant) against the first recorded variant; an arm "
            "with no sample reports p_value: null."
        ),
    )


@router.get("/{workspace_id}/experiments", response_model=ExperimentsListOut)
def experiments(ctx: ReadAccess, db: DbSession) -> ExperimentsListOut:
    rows = (
        db.execute(
            select(Experiment)
            .where(Experiment.workspace_id == ctx.workspace_id)
            .options(selectinload(Experiment.results))
            .order_by(Experiment.id.desc())
        )
        .scalars()
        .all()
    )
    out = []
    for exp in rows:
        control = min(exp.results, key=lambda r: r.id, default=None)
        out.append(_experiment_out(exp, control))
    return ExperimentsListOut(experiments=out)


@router.post("/{workspace_id}/experiments", status_code=201, response_model=ExperimentOut)
def create_experiment(ctx: WriteAccess, db: DbSession, body: ExperimentIn) -> ExperimentOut:
    """Create an experiment with >= 2 variants; stats computed on the spot."""
    if len({v.variant for v in body.variants}) != len(body.variants):
        raise HTTPException(status_code=422, detail="Variant names must be distinct.")
    if body.feature_request_id is not None:
        _feature_or_404(db, ctx.workspace_id, body.feature_request_id)
    exp = Experiment(
        workspace_id=ctx.workspace_id,
        name=body.name,
        hypothesis=body.hypothesis,
        primary_metric=body.primary_metric,
        status="running" if body.started_on else "draft",
        started_on=body.started_on,
        feature_request_id=body.feature_request_id,
    )
    db.add(exp)
    db.flush()

    control = body.variants[0]
    for index, variant in enumerate(body.variants):
        if index == 0:
            lift: float | None = 0.0
            p_value: float | None = None
            significant = False
        else:
            lift, p_value, significant = two_proportion_z_test(
                control.conversion_rate, control.sample_size,
                variant.conversion_rate, variant.sample_size,
            )
        db.add(
            ExperimentResult(
                experiment_id=exp.id,
                variant=variant.variant,
                sample_size=variant.sample_size,
                metric_value=variant.metric_value,
                conversion_rate=variant.conversion_rate,
                lift=lift,
                p_value=p_value,
                is_significant=significant,
            )
        )
    db.commit()
    db.refresh(exp)
    control_row = min(exp.results, key=lambda r: r.id, default=None)
    return _experiment_out(exp, control_row)


@router.post(
    "/{workspace_id}/experiments/{experiment_id}/results",
    status_code=201,
    response_model=ExperimentOut,
)
def add_result(
    ctx: WriteAccess, db: DbSession, experiment_id: int, body: VariantResultIn
) -> ExperimentOut:
    """Record (or replace) a variant's measurement with recomputed statistics."""
    exp = db.execute(
        select(Experiment).where(
            Experiment.id == experiment_id, Experiment.workspace_id == ctx.workspace_id
        )
    ).scalars().first()
    if exp is None:
        raise HTTPException(status_code=404, detail="Experiment not found")
    results = sorted(exp.results, key=lambda r: r.id)
    control = results[0] if results else None

    existing = next((r for r in results if r.variant == body.variant), None)
    if control is not None and existing is not None and existing.id == control.id:
        # The control's own numbers changed: recompute every other arm.
        existing.sample_size = body.sample_size
        existing.conversion_rate = body.conversion_rate
        existing.metric_value = body.metric_value
        db.flush()
        for other in results:
            if other.id == existing.id:
                continue
            lift, p_value, significant = two_proportion_z_test(
                existing.conversion_rate, existing.sample_size,
                other.conversion_rate, other.sample_size,
            )
            other.lift, other.p_value, other.is_significant = lift, p_value, significant
    elif existing is not None:
        existing.sample_size = body.sample_size
        existing.conversion_rate = body.conversion_rate
        existing.metric_value = body.metric_value
        if control is not None:
            lift, p_value, significant = two_proportion_z_test(
                control.conversion_rate, control.sample_size,
                existing.conversion_rate, existing.sample_size,
            )
            existing.lift, existing.p_value, existing.is_significant = (
                lift, p_value, significant,
            )
    else:
        row = ExperimentResult(
            experiment_id=exp.id,
            variant=body.variant,
            sample_size=body.sample_size,
            metric_value=body.metric_value,
            conversion_rate=body.conversion_rate,
        )
        if control is not None:
            lift, p_value, significant = two_proportion_z_test(
                control.conversion_rate, control.sample_size,
                row.conversion_rate, row.sample_size,
            )
            row.lift, row.p_value, row.is_significant = lift, p_value, significant
        else:
            row.lift, row.p_value, row.is_significant = 0.0, None, False
        db.add(row)

    if exp.status == "draft" and exp.started_on is None:
        exp.started_on = date.today()
        exp.status = ExperimentStatus.RUNNING
    db.commit()
    db.refresh(exp)
    control_row = min(exp.results, key=lambda r: r.id, default=None)
    return _experiment_out(exp, control_row)
