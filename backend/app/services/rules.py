"""Deterministic decision rules behind Decision Intelligence (Phase 10, ADR-024).

Four local rules turn stored rows into evidence-backed findings — no LLM, no
paid API, no model call, exactly the "deterministic, local explanation logic"
the module promises:

===================  =========================================================
Rule                 Fires when
===================  =========================================================
``revenue_decline``  the default metric fell at least ``DECLINE_THRESHOLD``
                     against the equal-length previous period
``revenue_growth``   it rose at least ``GROWTH_THRESHOLD`` (an opportunity)
``metric_anomaly``   a bucket's modified z-score (ADR-022) exceeds 3.5
``churn_risk``       at least one B2C buyer scores ``high`` on the transparent
                     churn heuristic
===================  =========================================================

Every threshold, priority mapping and confidence value is a published
constant below, so a scan is reproducible: the same rows always produce the
same findings with the same words. Scanning is **idempotent** — a rule whose
recommendation is still open is skipped, never duplicated — while a rule that
was rejected or already measured may fire again with fresh evidence.

B2B workspaces skip ``churn_risk``: buyer churn is a B2C concept and account
health (Phase 5) already covers subscription churn.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.commerce import Transaction
from app.models.decisions import Recommendation
from app.models.enums import (
    BusinessModel,
    Priority,
    RecommendationStatus,
    TransactionStatus,
)
from app.services.analytics.buckets import Granularity, previous_range
from app.services.analytics.engine import EvaluationContext, _dt_span
from app.services.analytics.stats import growth_rate
from app.services.predictive import (
    ANOMALY_THRESHOLD,
    CHURN_WEIGHTS,
    MIN_FORECAST_POINTS,
    churn_risk,
    detect_anomalies,
)

__all__ = [
    "ANOMALY_RULE",
    "CHURN_RULE",
    "CONFIDENCE",
    "DECLINE_THRESHOLD",
    "GROWTH_THRESHOLD",
    "Finding",
    "OPEN_STATUSES",
    "RULES",
    "TRANSITIONS",
    "evaluated_rules",
    "persist",
    "scan",
]

# --------------------------------------------------------------------------- #
# Thresholds and lifecycle (all documented in ADR-024)
# --------------------------------------------------------------------------- #

DECLINE_THRESHOLD = -0.10  # a fall this deep raises a decline finding
GROWTH_THRESHOLD = 0.20  # a rise this deep raises an opportunity finding
CRITICAL_DECLINE = -0.25  # a fall this deep is 'critical', not merely 'high'
STRONG_GROWTH = 0.50  # a rise this deep outranks a modest one
CHURN_HIGH_RISK = 0.6  # matches predictive.churn_risk's 'high' label
CHURN_CRITICAL_BUYERS = 3  # this many at-risk buyers is 'critical'

DECLINE_RULE = "revenue_decline"
GROWTH_RULE = "revenue_growth"
ANOMALY_RULE = "metric_anomaly"
CHURN_RULE = "churn_risk"

RULES: tuple[str, ...] = (DECLINE_RULE, GROWTH_RULE, ANOMALY_RULE, CHURN_RULE)

# Deterministic thresholds yield no statistical confidence interval, so each
# number is the documented strength of the rule's evidence — how directly the
# finding follows from the stored rows — not a probability that the advice is
# right. The UI must show it as evidence strength, never as a success chance.
CONFIDENCE: dict[str, float] = {
    DECLINE_RULE: 0.9,
    GROWTH_RULE: 0.8,
    ANOMALY_RULE: 0.7,
    CHURN_RULE: 0.75,
}

# Allowed status transitions for PATCH. `implemented → outcome_measured` is
# deliberately absent: that move happens only by recording an outcome, so a
# measured state can never be claimed without a measurement.
TRANSITIONS: dict[str, tuple[str, ...]] = {
    "detected": ("reviewed", "rejected"),
    "reviewed": ("accepted", "rejected"),
    "accepted": ("implemented", "rejected"),
    "implemented": (),
    "rejected": (),
    "outcome_measured": (),
}

# Recommendations in these states keep their rule busy (no duplicate scan).
OPEN_STATUSES: frozenset[str] = frozenset(
    {
        str(RecommendationStatus.DETECTED),
        str(RecommendationStatus.REVIEWED),
        str(RecommendationStatus.ACCEPTED),
        str(RecommendationStatus.IMPLEMENTED),
    }
)


# --------------------------------------------------------------------------- #
# Findings
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Finding:
    """One rule's verdict for a range — the exact text a recommendation gets."""

    rule: str
    title: str
    problem: str
    supporting_metrics: list[dict[str, object]]
    evidence: dict[str, object]
    impact: str
    action: str
    priority: str
    confidence: float


def evaluated_rules(model: BusinessModel) -> tuple[str, ...]:
    """The rules `scan` runs for this business model (B2B skips buyer churn)."""
    if model == BusinessModel.B2C:
        return RULES
    return tuple(rule for rule in RULES if rule != CHURN_RULE)


def _range_fact(start: date, end: date) -> dict[str, str]:
    return {"from": start.isoformat(), "to": end.isoformat()}


def _filled(values: Sequence[float | None]) -> list[float]:
    """Forward-fill undefined buckets (leading ones become 0) — the same
    honest treatment the predictive endpoints use, never a silent drop."""
    filled: list[float] = []
    last = 0.0
    for value in values:
        if value is None:
            filled.append(last)
        else:
            last = value
            filled.append(value)
    return filled


# --------------------------------------------------------------------------- #
# Rule 1 + 2: period-over-period trend
# --------------------------------------------------------------------------- #


def _trend_findings(
    db: Session,
    workspace_id: int,
    metric: str,
    metric_label: str,
    start: date,
    end: date,
    granularity: Granularity,
) -> list[Finding]:
    previous_start, previous_end = previous_range(start, end)
    current = EvaluationContext(db, workspace_id, start, end, granularity).run(metric).total
    previous = (
        EvaluationContext(db, workspace_id, previous_start, previous_end, granularity)
        .run(metric)
        .total
    )
    if current is None or previous is None:
        return []
    growth = growth_rate(current, previous)
    if growth is None:
        # No comparable previous period (empty or zero): silence beats a
        # fabricated 0 % change (ADR-004).
        return []

    comparison = (
        f"{metric_label} reached {current:,.2f} against {previous:,.2f} in the "
        f"equal-length previous period ({previous_start.isoformat()} to "
        f"{previous_end.isoformat()})"
    )
    range_fact = _range_fact(start, end)
    previous_fact = _range_fact(previous_start, previous_end)
    delta = current - previous
    findings: list[Finding] = []

    if growth <= DECLINE_THRESHOLD:
        findings.append(
            Finding(
                rule=DECLINE_RULE,
                title=f"{metric_label} fell {abs(growth):.0%} versus the previous period",
                problem=(
                    f"{comparison} — a {abs(growth):.1%} fall, past the "
                    f"{abs(DECLINE_THRESHOLD):.0%} alert threshold."
                ),
                supporting_metrics=[
                    {
                        "name": metric,
                        "value": round(current, 4),
                        "reference": round(previous, 4),
                        "change": round(growth, 4),
                        "note": f"vs {previous_start.isoformat()} – {previous_end.isoformat()}",
                    }
                ],
                evidence={
                    "rule": DECLINE_RULE,
                    "metric": metric,
                    "range": range_fact,
                    "facts": {
                        "growth": round(growth, 4),
                        "threshold": DECLINE_THRESHOLD,
                        "current": round(current, 4),
                        "previous": round(previous, 4),
                        "previous_range": previous_fact,
                    },
                },
                impact=(
                    f"The gap to the previous period is {delta:,.2f} "
                    f"{metric_label.lower()}; closing it restores the prior run-rate."
                ),
                action=(
                    "Find where the gap opened: compare channels, segments and top "
                    "products against the previous period, then fix the largest "
                    "contributor first."
                ),
                priority="critical" if growth <= CRITICAL_DECLINE else "high",
                confidence=CONFIDENCE[DECLINE_RULE],
            )
        )

    if growth >= GROWTH_THRESHOLD:
        findings.append(
            Finding(
                rule=GROWTH_RULE,
                title=f"{metric_label} grew {growth:.0%} versus the previous period",
                problem=(
                    f"{comparison} — a {growth:.1%} rise, past the "
                    f"{GROWTH_THRESHOLD:.0%} opportunity threshold."
                ),
                supporting_metrics=[
                    {
                        "name": metric,
                        "value": round(current, 4),
                        "reference": round(previous, 4),
                        "change": round(growth, 4),
                        "note": f"vs {previous_start.isoformat()} – {previous_end.isoformat()}",
                    }
                ],
                evidence={
                    "rule": GROWTH_RULE,
                    "metric": metric,
                    "range": range_fact,
                    "facts": {
                        "growth": round(growth, 4),
                        "threshold": GROWTH_THRESHOLD,
                        "current": round(current, 4),
                        "previous": round(previous, 4),
                        "previous_range": previous_fact,
                    },
                },
                impact=(
                    f"The period added {delta:,.2f} {metric_label.lower()} over the "
                    f"previous one; repeating the driver compounds."
                ),
                action=(
                    "Double down: identify what changed (campaign, pricing, mix) and "
                    "repeat it while the trend holds."
                ),
                priority="high" if growth >= STRONG_GROWTH else "medium",
                confidence=CONFIDENCE[GROWTH_RULE],
            )
        )

    return findings


# --------------------------------------------------------------------------- #
# Rule 3: bucket anomalies (modified z-scores, ADR-022)
# --------------------------------------------------------------------------- #


def _anomaly_findings(
    db: Session,
    workspace_id: int,
    metric: str,
    metric_label: str,
    start: date,
    end: date,
    granularity: Granularity,
) -> list[Finding]:
    context = EvaluationContext(db, workspace_id, start, end, granularity)
    series = context.run(metric).series
    values = _filled([value for _, value in series])
    if len(values) < MIN_FORECAST_POINTS:
        # Too few buckets to call any deviation unusual (ADR-004).
        return []

    z_scores, flags, median, mad = detect_anomalies(values)
    flagged = [
        (bucket, value, z)
        for (bucket, _), value, z, keep in zip(series, values, z_scores, flags, strict=True)
        if keep
    ]
    if not flagged:
        return []

    bucket, value, z = max(flagged, key=lambda item: abs(item[1] - median))
    dip = value < median
    z_text = "undefined (constant series)" if z is None else f"{z:g}"
    range_fact = _range_fact(start, end)

    return [
        Finding(
            rule=ANOMALY_RULE,
            title=(
                f"{metric_label} {'dipped' if dip else 'spiked'} to {value:,.2f} "
                f"on {bucket}"
            ),
            problem=(
                f"{len(flagged)} of {len(values)} {granularity} buckets deviate more "
                f"than {ANOMALY_THRESHOLD} modified z-scores from the range median of "
                f"{median:,.2f}; the sharpest is {bucket} at {value:,.2f} "
                f"(z = {z_text})."
            ),
            supporting_metrics=[
                {
                    "name": metric,
                    "value": round(item_value, 4),
                    "reference": round(median, 4),
                    "change": None if item_z is None else round(item_z, 4),
                    "note": f"period {item_bucket}",
                }
                for item_bucket, item_value, item_z in flagged[:5]
            ],
            evidence={
                "rule": ANOMALY_RULE,
                "metric": metric,
                "range": range_fact,
                "facts": {
                    "threshold": ANOMALY_THRESHOLD,
                    "median": round(median, 4),
                    "mad": round(mad, 4),
                    "granularity": str(granularity),
                    "flagged": [
                        {
                            "period": item_bucket,
                            "value": round(item_value, 4),
                            "z": None if item_z is None else round(item_z, 4),
                        }
                        for item_bucket, item_value, item_z in flagged
                    ],
                },
            },
            impact=(
                f"The {bucket} bucket lost {median - value:,.2f} against the range "
                f"median — check the funnel and top products for that period."
                if dip
                else f"The {bucket} bucket ran {value - median:,.2f} above the range "
                f"median — check which channel or product drove it."
            ),
            action=(
                "Inspect the flagged period end-to-end (traffic, conversion, top "
                "SKUs) before the dip repeats."
                if dip
                else "Reproduce what worked in the flagged period: isolate the driver "
                "and schedule it again."
            ),
            priority="high" if dip else "medium",
            confidence=CONFIDENCE[ANOMALY_RULE],
        )
    ]


# --------------------------------------------------------------------------- #
# Rule 4: buyer churn risk (B2C only)
# --------------------------------------------------------------------------- #


def _churn_findings(db: Session, workspace_id: int, start: date, end: date) -> list[Finding]:
    rows = db.execute(
        select(Transaction.customer_id, Transaction.ordered_at)
        .where(
            Transaction.workspace_id == workspace_id,
            Transaction.status == TransactionStatus.PAID,
            *_dt_span(Transaction.ordered_at, start, end),
        )
        .order_by(Transaction.customer_id, Transaction.ordered_at)
    ).all()
    if not rows:
        return []

    per_customer: dict[int, list[datetime]] = {}
    for customer_id, ordered_at in rows:
        per_customer.setdefault(int(customer_id), []).append(ordered_at)

    at_risk: list[tuple[int, float]] = []
    for customer_id, stamps in per_customer.items():
        gaps = [
            (later - earlier).total_seconds() / 86400
            for earlier, later in zip(stamps, stamps[1:], strict=False)
        ]
        average_gap = sum(gaps) / len(gaps) if gaps else None
        recency_days = (end - stamps[-1].date()).days
        score = churn_risk(recency_days, len(stamps), average_gap)
        if score["risk"] >= CHURN_HIGH_RISK:
            at_risk.append((customer_id, float(score["risk"])))
    if not at_risk:
        return []

    net: Any = db.execute(
        select(func.sum(Transaction.total - Transaction.tax)).where(
            Transaction.workspace_id == workspace_id,
            Transaction.status == TransactionStatus.PAID,
            Transaction.customer_id.in_([customer_id for customer_id, _ in at_risk]),
            *_dt_span(Transaction.ordered_at, start, end),
        )
    ).scalar()
    at_risk_value = float(net or 0)
    highest = max(risk for _, risk in at_risk)
    count = len(at_risk)
    range_fact = _range_fact(start, end)

    return [
        Finding(
            rule=CHURN_RULE,
            title=f"{count} buyer{'s' if count != 1 else ''} at high churn risk",
            problem=(
                f"{count} of {len(per_customer)} buyers paying between "
                f"{start.isoformat()} and {end.isoformat()} score at least "
                f"{CHURN_HIGH_RISK} on the recency/frequency/cadence heuristic "
                f"(highest {highest:.2f}). No outcome labels exist yet, so this is "
                f"a transparent heuristic, not a trained classifier."
            ),
            supporting_metrics=[
                {
                    "name": CHURN_RULE,
                    "value": float(count),
                    "reference": float(len(per_customer)),
                    "change": round(highest, 4),
                    "note": f"buyers with risk ≥ {CHURN_HIGH_RISK}; change = highest score",
                }
            ],
            evidence={
                "rule": CHURN_RULE,
                "metric": None,
                "range": range_fact,
                "facts": {
                    "threshold": CHURN_HIGH_RISK,
                    "high_risk": count,
                    "scored": len(per_customer),
                    "highest_risk": round(highest, 4),
                    "at_risk_value": round(at_risk_value, 2),
                    "customer_ids": [customer_id for customer_id, _ in at_risk[:20]],
                    "weights": dict(CHURN_WEIGHTS),
                },
            },
            impact=(
                f"Buyers worth {at_risk_value:,.2f} in this range are the ones "
                f"drifting away; winning them back costs less than replacing them."
            ),
            action=(
                "Reach out to the at-risk buyers now: a targeted win-back offer beats "
                "re-acquiring them later; check the signup path they came through."
            ),
            priority="critical" if count >= CHURN_CRITICAL_BUYERS else "high",
            confidence=CONFIDENCE[CHURN_RULE],
        )
    ]


# --------------------------------------------------------------------------- #
# Scan and persistence
# --------------------------------------------------------------------------- #


def scan(
    db: Session,
    workspace_id: int,
    *,
    model: BusinessModel,
    metric: str,
    metric_label: str,
    start: date,
    end: date,
    granularity: Granularity,
) -> list[Finding]:
    """Run every rule that applies to this workspace's business model."""
    findings = _trend_findings(
        db, workspace_id, metric, metric_label, start, end, granularity
    )
    findings += _anomaly_findings(
        db, workspace_id, metric, metric_label, start, end, granularity
    )
    if model == BusinessModel.B2C:
        findings += _churn_findings(db, workspace_id, start, end)
    return findings


def persist(
    db: Session, workspace_id: int, findings: Sequence[Finding]
) -> tuple[list[Recommendation], int]:
    """Create one recommendation per finding, skipping rules already open.

    Returns the created rows and how many findings were skipped because the
    same rule already has an open recommendation — re-scanning never
    duplicates advice, and a rejected or measured rule may fire again.
    """
    open_rules = {
        str(row.evidence.get("rule", ""))
        for row in db.execute(
            select(Recommendation).where(Recommendation.workspace_id == workspace_id)
        )
        .scalars()
        .all()
        if str(row.status) in OPEN_STATUSES
    }

    created: list[Recommendation] = []
    skipped = 0
    for finding in findings:
        if finding.rule in open_rules:
            skipped += 1
            continue
        created.append(
            Recommendation(
                workspace_id=workspace_id,
                title=finding.title,
                problem_detected=finding.problem,
                supporting_metrics=finding.supporting_metrics,
                evidence=finding.evidence,
                impact_estimate=finding.impact,
                confidence=finding.confidence,
                suggested_action=finding.action,
                priority=Priority(finding.priority),
                source_module="rules",
                status=RecommendationStatus.DETECTED,
            )
        )
        open_rules.add(finding.rule)

    db.add_all(created)
    db.commit()
    return created, skipped
