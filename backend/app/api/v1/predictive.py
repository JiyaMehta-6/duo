"""Predictive Intelligence: forecasting, anomalies, churn risk, registry.

Everything here is computed locally from stored rows (ADR-022): an ordinary
least-squares trend with a **time-aware holdout** (the last 20 % of the
series is never seen by the fit, so the reported error is measured on data
the fit did not train on), Iglewicz–Hoaglin modified z-scores for anomaly
detection, and a transparent weighted recency/frequency/cadence score for
churn risk whose components are returned alongside the number.

No model ever pretends to be sure: ranges too small to model are refused
with 422 and an actionable message (ADR-004), the holdout error is always
reported with the fit, and the churn score is labelled a heuristic (no
outcome labels exist, so no precision/recall is invented).

The registry persists every training run — version, metrics, limitations
and validation strategy — plus its predictions, so run history is auditable.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import DbSession, WorkspaceContext, require_permission
from app.api.v1.analytics import (
    PLACES,
    ReadAccess,
    _granularity,
    _info,
    _metric_or_404,
    _model,
    _resolve_range,
)
from app.models.base import utcnow
from app.models.commerce import Customer, Transaction
from app.models.enums import ModelRunStatus, ModelTaskType, TransactionStatus
from app.models.ml import ModelRegistry, ModelRun, Prediction
from app.schemas.analytics import PointOut, RangeOut
from app.schemas.predictive import (
    AnomalyPointOut,
    AnomalyReportOut,
    ChurnCustomerOut,
    ChurnReportOut,
    ForecastOut,
    ForecastPointOut,
    ModelDetailOut,
    ModelListOut,
    ModelOut,
    ModelRunOut,
    PredictionOut,
    TrainIn,
)
from app.services.analytics.buckets import Bucket, Granularity, make_buckets
from app.services.analytics.engine import EvaluationContext, _dt_span
from app.services.predictive import (
    MIN_FORECAST_POINTS,
    ChurnScore,
    InsufficientData,
    churn_risk,
    detect_anomalies,
    fit_forecast,
    predict,
)

router = APIRouter(prefix="/workspaces", tags=["predictive"])

WriteAccess = Annotated[WorkspaceContext, Depends(require_permission("data:write"))]

# Training jobs this build can actually run (local estimators only).
FORECAST = "revenue_forecast"
ANOMALY = "metric_anomaly"
CHURN = "customer_churn"

SPECS: dict[str, dict[str, Any]] = {
    FORECAST: {
        "task": ModelTaskType.FORECASTING,
        "display": "Metric forecast",
        "algorithm": "ordinary least-squares trend with time-aware holdout",
        "features": ["period_index"],
        "problem": "Project a metric's recent trend forward and report the "
        "holdout error measured on the last 20% of periods.",
        "target": "metric_value",
    },
    ANOMALY: {
        "task": ModelTaskType.ANOMALY_DETECTION,
        "display": "Metric anomaly detection",
        "algorithm": "Iglewicz-Hoaglin modified z-score",
        "features": ["period_value", "median", "mad"],
        "problem": "Flag periods that deviate from the series median by more "
        "than 3.5 modified z-scores.",
        "target": "period_value",
    },
    CHURN: {
        "task": ModelTaskType.CLASSIFICATION,
        "display": "Customer churn risk",
        "algorithm": "weighted recency/frequency/cadence score",
        "features": ["recency_days", "order_count", "avg_order_gap_days"],
        "problem": "Score every buyer's churn risk from how long ago and how "
        "often they paid, exposing each component.",
        "target": "churn_risk",
    },
}

VALIDATION = {
    FORECAST: "time-aware holdout: last 20% of periods, minimum 2",
    ANOMALY: "descriptive: modified z-score against the range median",
    CHURN: "none: transparent heuristic, no outcome labels available",
}

CHURN_NOTE = (
    "Risk is a transparent heuristic over recency (0.5), frequency (0.3) and "
    "order cadence (0.2) — not a trained classifier, because no outcome "
    "labels exist yet. CLV = value in range + annualised run-rate x (1 - risk)."
)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _default_metric(model: object) -> str:
    return "mrr" if getattr(model, "value", "") == "b2b" else "revenue"


def _filled(values: list[float | None]) -> tuple[list[float], int]:
    """Forward-fill undefined periods (leading ones become 0) and report how
    many periods were filled so the limitation is visible, never silent."""
    filled: list[float] = []
    count = 0
    last = 0.0
    for value in values:
        if value is None:
            count += 1
            filled.append(last)
        else:
            last = value
            filled.append(value)
    return filled, count


def _future_buckets(last: Bucket, granularity: Granularity, horizon: int) -> list[Bucket]:
    """The `horizon` buckets immediately after `last`, correctly labelled for
    day, week and month granularities."""
    step_days = {"day": 1, "week": 7, "month": 31}[granularity]
    future = make_buckets(
        last.end, last.end + timedelta(days=step_days * horizon), granularity
    )
    return future[:horizon]


def _series_values(ctx: EvaluationContext, key: str) -> tuple[list[str], list[float], int]:
    result = ctx.run(key)
    labels = [period for period, _ in result.series]
    values, filled = _filled([value for _, value in result.series])
    return labels, values, filled


def _insufficient(message: str) -> HTTPException:
    return HTTPException(status_code=422, detail=message)


def _order_rows(db: Session, ws: int, start: date, end: date) -> list[tuple[int, datetime]]:
    """(customer_id, ordered_at) for every paid order in the range, ordered
    per customer so cadence gaps are computed in sequence."""
    stmt = (
        select(Transaction.customer_id, Transaction.ordered_at)
        .where(
            Transaction.workspace_id == ws,
            Transaction.status == TransactionStatus.PAID,
            *_dt_span(Transaction.ordered_at, start, end),
        )
        .order_by(Transaction.customer_id, Transaction.ordered_at)
    )
    return [(row[0], row[1]) for row in db.execute(stmt).all()]


def _run_out(run: ModelRun) -> ModelRunOut:
    return ModelRunOut(
        id=run.id,
        version=run.version,
        status=str(run.status),
        metrics=run.metrics,
        limitations=run.limitations,
        train_rows=run.train_rows,
        test_rows=run.test_rows,
        validation_strategy=run.validation_strategy,
        created_at=run.created_at.isoformat(),
    )


def _model_out(model: ModelRegistry) -> ModelOut:
    runs = sorted(model.runs, key=lambda r: r.version, reverse=True)
    return ModelOut(
        id=model.id,
        model_key=model.model_key,
        display_name=model.display_name,
        task_type=str(model.task_type),
        target=model.target,
        algorithm=model.algorithm,
        runs=[_run_out(run) for run in runs],
    )


def _detail(db: Session, model: ModelRegistry) -> ModelDetailOut:
    latest = max(model.runs, key=lambda r: r.version, default=None)
    predictions: list[Prediction] = []
    if latest is not None:
        predictions = list(
            db.execute(
                select(Prediction)
                .where(Prediction.model_run_id == latest.id)
                .order_by(Prediction.id)
                .limit(500)
            )
            .scalars()
            .all()
        )
    return ModelDetailOut(
        model=_model_out(model),
        predictions=[
            PredictionOut(
                id=pred.id,
                entity_type=pred.entity_type,
                entity_id=pred.entity_id,
                score=pred.score,
                output=pred.output,
                for_date=pred.for_date.isoformat() if pred.for_date else None,
            )
            for pred in predictions
        ],
    )


def _registry_entry(db: Session, ws: int, key: str) -> ModelRegistry:
    spec = SPECS[key]
    row = db.execute(
        select(ModelRegistry).where(
            ModelRegistry.workspace_id == ws, ModelRegistry.model_key == key
        )
    ).scalars().first()
    if row is None:
        row = ModelRegistry(
            workspace_id=ws,
            model_key=key,
            display_name=str(spec["display"]),
            task_type=spec["task"],
            target=str(spec["target"]),
            features=list(spec["features"]),
            problem_definition=str(spec["problem"]),
            algorithm=str(spec["algorithm"]),
        )
        db.add(row)
        db.flush()
    return row


# --------------------------------------------------------------------------- #
# Live reports (read-only, nothing is persisted)
# --------------------------------------------------------------------------- #


@router.get("/{workspace_id}/forecast", response_model=ForecastOut)
def forecast(
    ctx: ReadAccess,
    db: DbSession,
    metric: str | None = None,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    granularity: Granularity | None = None,
    horizon: Annotated[int, Query(ge=1, le=183, description="Periods to project")] = 14,
) -> ForecastOut:
    """Fit a trend on the range and project `horizon` periods ahead.

    The fit is validated on the last 20 % of periods it never trained on, so
    `fit` reports honest holdout error — not training error."""
    model = _model(ctx)
    key = metric or _default_metric(model)
    definition = _metric_or_404(key, model)
    start, end = _resolve_range(date_from, date_to)
    gran = _granularity(start, end, granularity)

    context = EvaluationContext(db, ctx.workspace_id, start, end, gran)
    labels, values, filled = _series_values(context, key)

    try:
        result = fit_forecast(values, metric_unit=definition.unit)
    except InsufficientData as exc:
        raise _insufficient(str(exc)) from exc

    future = _future_buckets(context.buckets[-1], gran, horizon)
    projected = predict(result, len(values), len(future))

    return ForecastOut(
        metric=_info(definition),
        range=_range_out(start, end),
        granularity=gran,
        horizon=len(future),
        history=[
            PointOut(period=period, value=_r(value, definition.unit))
            for period, value in zip(labels, values, strict=True)
        ],
        forecast=[
            ForecastPointOut(
                period=bucket.label,
                value=_r(value, definition.unit),
                lower=_r(lower, definition.unit),
                upper=_r(upper, definition.unit),
            )
            for bucket, (value, lower, upper) in zip(future, projected, strict=True)
        ],
        fit=result.metrics,
        train_rows=result.train_rows,
        test_rows=result.test_rows,
        limitations={
            **result.limitations,
            "filled_periods": filled,
            "note": (
                f"{result.limitations['note']} "
                + (f"{filled} undefined period(s) were forward-filled. " if filled else "")
                + "Prediction intervals describe trend residual spread, not "
                "external drivers."
            ),
        },
    )


@router.get("/{workspace_id}/anomalies", response_model=AnomalyReportOut)
def anomalies(
    ctx: ReadAccess,
    db: DbSession,
    metric: str | None = None,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    granularity: Granularity | None = None,
) -> AnomalyReportOut:
    """Flag periods whose modified z-score exceeds 3.5 (Iglewicz–Hoaglin)."""
    model = _model(ctx)
    key = metric or _default_metric(model)
    definition = _metric_or_404(key, model)
    start, end = _resolve_range(date_from, date_to)
    gran = _granularity(start, end, granularity)

    context = EvaluationContext(db, ctx.workspace_id, start, end, gran)
    labels, values, _ = _series_values(context, key)
    if len(values) < MIN_FORECAST_POINTS:
        raise _insufficient(
            f"Anomaly detection needs at least {MIN_FORECAST_POINTS} periods; "
            f"this range has {len(values)}. Widen the date range."
        )

    z_scores, flags, median, mad = detect_anomalies(values)
    return AnomalyReportOut(
        metric=_info(definition),
        range=_range_out(start, end),
        granularity=gran,
        points=[
            AnomalyPointOut(period=period, value=value, z=z, flagged=flagged)
            for period, value, z, flagged in zip(labels, values, z_scores, flags, strict=True)
        ],
        threshold=3.5,
        median=median,
        mad=mad,
        anomalies=sum(1 for flagged in flags if flagged),
    )


@router.get("/{workspace_id}/churn-risk", response_model=ChurnReportOut)
def churn_risk_report(
    ctx: ReadAccess,
    db: DbSession,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
) -> ChurnReportOut:
    """Churn risk and a CLV estimate for every buyer in the range (B2C only).

    Recency is measured against the range end so the report is reproducible
    for any historical window."""
    if _model(ctx).value != "b2c":
        raise HTTPException(
            status_code=404,
            detail=(
                "Customer churn risk models B2C buyers; a b2b workspace uses "
                "account health instead."
            ),
        )
    start, end = _resolve_range(date_from, date_to)
    span_days = (end - start).days + 1

    rows = _order_rows(db, ctx.workspace_id, start, end)
    if not rows:
        return ChurnReportOut(
            range=_range_out(start, end),
            customers_scored=0,
            high=0,
            medium=0,
            low=0,
            customers=[],
            note=CHURN_NOTE,
        )

    per_customer: dict[int, list[datetime]] = {}
    for customer_id, ordered_at in rows:
        per_customer.setdefault(customer_id, []).append(ordered_at)

    emails = {
        row[0]: row[1]
        for row in db.execute(
            select(Customer.id, Customer.email).where(Customer.id.in_(per_customer))
        ).all()
    }

    scored: list[tuple[int, ChurnScore, list[datetime]]] = []
    for customer_id, stamps in per_customer.items():
        gaps = [
            (b - a).total_seconds() / 86400
            for a, b in zip(stamps, stamps[1:], strict=False)
        ]
        avg_gap = sum(gaps) / len(gaps) if gaps else None
        last_days = (end - stamps[-1].date()).days
        scored.append((customer_id, churn_risk(last_days, len(stamps), avg_gap), stamps))

    values = _net_values(db, ctx.workspace_id, start, end)
    customers: list[ChurnCustomerOut] = []
    for customer_id, score, stamps in scored:
        net = values.get(customer_id, 0.0)
        annualised = net / span_days * 365
        clv = net + annualised * (1 - float(score["risk"]))
        customers.append(
            ChurnCustomerOut(
                customer_id=customer_id,
                email=emails.get(customer_id, f"customer#{customer_id}"),
                risk=float(score["risk"]),
                label=str(score["label"]),
                components={k: float(v) for k, v in score["components"].items()},
                orders=len(stamps),
                last_order_on=stamps[-1].date().isoformat(),
                value=round(net, 2),
                clv_estimate=round(clv, 2),
            )
        )

    customers.sort(key=lambda row: row.risk, reverse=True)
    return ChurnReportOut(
        range=_range_out(start, end),
        customers_scored=len(customers),
        high=sum(1 for row in customers if row.label == "high"),
        medium=sum(1 for row in customers if row.label == "medium"),
        low=sum(1 for row in customers if row.label == "low"),
        customers=customers[:limit],
        note=CHURN_NOTE,
    )


def _net_values(db: Session, ws: int, start: date, end: date) -> dict[int, float]:
    stmt = (
        select(
            Transaction.customer_id,
            func.sum(Transaction.total - Transaction.tax),
        )
        .where(
            Transaction.workspace_id == ws,
            Transaction.status == TransactionStatus.PAID,
            *_dt_span(Transaction.ordered_at, start, end),
        )
        .group_by(Transaction.customer_id)
    )
    out: dict[int, float] = {}
    for row in db.execute(stmt).all():
        total: Any = row[1]
        out[int(row[0])] = float(total or 0)
    return out


def _range_out(start: date, end: date) -> RangeOut:
    return RangeOut(**{"from": start.isoformat(), "to": end.isoformat()})


def _r(value: float, unit: str) -> float:
    return round(value, PLACES[unit])


# --------------------------------------------------------------------------- #
# Model registry: list, detail, train
# --------------------------------------------------------------------------- #


@router.get("/{workspace_id}/models", response_model=ModelListOut)
def list_models(ctx: ReadAccess, db: DbSession) -> ModelListOut:
    """Every registered model for this workspace with its full run history."""
    rows = (
        db.execute(
            select(ModelRegistry)
            .where(ModelRegistry.workspace_id == ctx.workspace_id)
            .options(selectinload(ModelRegistry.runs))
            .order_by(ModelRegistry.model_key)
        )
        .scalars()
        .all()
    )
    return ModelListOut(models=[_model_out(row) for row in rows])


@router.get("/{workspace_id}/models/{model_key}", response_model=ModelDetailOut)
def model_detail(ctx: ReadAccess, db: DbSession, model_key: str) -> ModelDetailOut:
    """One model: registry metadata, run history and the latest run's
    persisted predictions."""
    row = db.execute(
        select(ModelRegistry).where(
            ModelRegistry.workspace_id == ctx.workspace_id,
            ModelRegistry.model_key == model_key,
        )
    ).scalars().first()
    if row is None:
        raise HTTPException(
            status_code=404,
            detail=f"Model '{model_key}' has not been trained in this workspace yet.",
        )
    return _detail(db, row)


@router.post("/{workspace_id}/models/{model_key}/train", status_code=201, response_model=ModelDetailOut)
def train(
    ctx: WriteAccess,
    db: DbSession,
    model_key: str,
    body: TrainIn | None = None,
) -> ModelDetailOut:
    """Run a local training job and persist the run with its predictions.

    Refuses with 422 when the range is too small to model honestly, and with
    404 for an unknown job or a job that does not apply to this workspace's
    business model."""
    if model_key not in SPECS:
        raise _insufficient(
            f"Unknown training job '{model_key}'. Available: {', '.join(SPECS)}."
        )
    options = body or TrainIn()
    model = _model(ctx)
    start, end = _resolve_range(options.date_from, options.date_to)

    if model_key == CHURN:
        if model.value != "b2c":
            raise HTTPException(
                status_code=404,
                detail=(
                    "Customer churn risk models B2C buyers; a b2b workspace "
                    "uses account health instead."
                ),
            )
        run, predictions = _train_churn(db, ctx.workspace_id, start, end)
    else:
        key = options.metric or _default_metric(model)
        definition = _metric_or_404(key, model)  # wrong-model metric = 404 (ADR-013)
        gran = _granularity(start, end, None)
        context = EvaluationContext(db, ctx.workspace_id, start, end, gran)
        labels, values, filled = _series_values(context, key)
        if model_key == FORECAST:
            run, predictions = _train_forecast(
                context, key, definition, values, filled, options.horizon or 14
            )
        else:
            run, predictions = _train_anomaly(
                db, context, key, definition, labels, values
            )

    db.add(run)
    db.flush()
    for entity_type, entity_id, score, output, for_date in predictions:
        db.add(
            Prediction(
                workspace_id=ctx.workspace_id,
                model_run_id=run.id,
                entity_type=entity_type,
                entity_id=entity_id,
                score=score,
                output=output,
                for_date=for_date,
            )
        )
    db.commit()
    db.refresh(run.model)
    return _detail(db, run.model)


def _new_run(model: ModelRegistry, train_rows: int, test_rows: int, metrics: dict,
             limitations: dict) -> ModelRun:
    version = max((r.version for r in model.runs), default=0) + 1
    now = utcnow()
    return ModelRun(
        model_id=model.id,
        version=version,
        status=ModelRunStatus.SUCCEEDED,
        metrics=metrics,
        limitations=limitations,
        train_rows=train_rows,
        test_rows=test_rows,
        validation_strategy=VALIDATION[str(model.model_key)],
        started_at=now,
        finished_at=now,
    )


def _train_forecast(
    context: EvaluationContext,
    key: str,
    definition: object,
    values: list[float],
    filled: int,
    horizon: int,
) -> tuple[ModelRun, list[tuple]]:
    try:
        result = fit_forecast(values, metric_unit=getattr(definition, "unit", "count"))
    except InsufficientData as exc:
        raise _insufficient(str(exc)) from exc

    model = _registry_entry(db=context.db, ws=context.workspace_id, key=FORECAST)
    future = _future_buckets(context.buckets[-1], context.granularity, horizon)
    projected = predict(result, len(values), len(future))
    run = _new_run(
        model,
        result.train_rows,
        result.test_rows,
        result.metrics,
        {**result.limitations, "filled_periods": filled},
    )
    predictions = [
        (
            "metric",
            0,
            value,
            {"period": bucket.label, "lower": lower, "upper": upper, "metric": key},
            datetime.combine(bucket.start, datetime.min.time()),
        )
        for bucket, (value, lower, upper) in zip(future, projected, strict=True)
    ]
    return run, predictions


def _train_anomaly(
    db: Session,
    context: EvaluationContext,
    key: str,
    definition: object,
    labels: list[str],
    values: list[float],
) -> tuple[ModelRun, list[tuple]]:
    if len(values) < MIN_FORECAST_POINTS:
        raise _insufficient(
            f"Anomaly detection needs at least {MIN_FORECAST_POINTS} periods; "
            f"this range has {len(values)}. Widen the date range."
        )
    z_scores, flags, _median, _mad = detect_anomalies(values)
    model = _registry_entry(db, context.workspace_id, ANOMALY)
    run = _new_run(
        model,
        len(values),
        0,
        {
            "anomalies": sum(1 for flagged in flags if flagged),
            "points": len(values),
            "threshold": 3.5,
        },
        {
            "small_dataset": len(values) < 12,
            "note": "Descriptive detector: no training, no labels; a flagged "
            "period is a prompt to look, not a proven cause.",
            "metric_unit": getattr(definition, "unit", "count"),
        },
    )
    predictions = [
        (
            "period",
            index,
            z,
            {"period": labels[index], "value": values[index], "metric": key, "flagged": flagged},
            None,
        )
        for index, (z, flagged) in enumerate(zip(z_scores, flags, strict=True))
        if flagged
    ]
    return run, predictions


def _train_churn(
    db: Session, ws: int, start: date, end: date
) -> tuple[ModelRun, list[tuple]]:
    rows = _order_rows(db, ws, start, end)
    if not rows:
        raise _insufficient(
            "No paid orders in this range, so churn risk cannot be scored. "
            "Widen the date range."
        )
    span_days = (end - start).days + 1
    values = _net_values(db, ws, start, end)
    per_customer: dict[int, list[datetime]] = {}
    for customer_id, ordered_at in rows:
        per_customer.setdefault(customer_id, []).append(ordered_at)

    model = _registry_entry(db, ws, CHURN)
    counts = {"high": 0, "medium": 0, "low": 0}
    predictions: list[tuple] = []
    for customer_id, stamps in per_customer.items():
        gaps = [
            (b - a).total_seconds() / 86400
            for a, b in zip(stamps, stamps[1:], strict=False)
        ]
        avg_gap = sum(gaps) / len(gaps) if gaps else None
        last_days = (end - stamps[-1].date()).days
        score = churn_risk(last_days, len(stamps), avg_gap)
        counts[str(score["label"])] += 1
        net = values.get(customer_id, 0.0)
        clv = net + (net / span_days * 365) * (1 - float(score["risk"]))
        predictions.append(
            (
                "customer",
                customer_id,
                float(score["risk"]),
                {
                    "label": score["label"],
                    "components": score["components"],
                    "value": round(net, 2),
                    "clv_estimate": round(clv, 2),
                    "orders": len(stamps),
                },
                None,
            )
        )

    run = _new_run(
        model,
        len(per_customer),
        0,
        {
            "customers_scored": len(per_customer),
            "high": counts["high"],
            "medium": counts["medium"],
            "low": counts["low"],
        },
        {
            "no_labels": True,
            "note": CHURN_NOTE,
        },
    )
    return run, predictions
