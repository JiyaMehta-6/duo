"""Pydantic schemas for Decision Intelligence (Phase 10, ADR-024)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

StatusLiteral = Literal[
    "detected", "reviewed", "accepted", "rejected", "implemented", "outcome_measured"
]


class SupportingMetricOut(BaseModel):
    """A metric that triggered the recommendation, with its reference value.

    `reference` is whatever the rule compared against (previous period, range
    median, buyers scored) and `change` is the delta or z-score — null means
    "not defined", never an invented zero.
    """

    name: str
    value: float | None = None
    reference: float | None = None
    change: float | None = None
    note: str = ""


class RuleEvidenceOut(BaseModel):
    """Where the finding came from: rule id, metric, range and raw facts."""

    rule: str = "manual"
    metric: str | None = None
    range: dict[str, str] = Field(default_factory=dict)
    facts: dict[str, Any] = Field(default_factory=dict)


class OutcomeOut(BaseModel):
    """One recorded outcome; `delta` is after − before when both exist."""

    id: int
    was_useful: bool | None
    metric_name: str
    metric_before: float | None
    metric_after: float | None
    delta: float | None
    notes: str
    measured_at: str


class RecommendationOut(BaseModel):
    id: int
    title: str
    problem_detected: str
    supporting_metrics: list[SupportingMetricOut]
    evidence: RuleEvidenceOut
    impact_estimate: str
    confidence: float | None
    suggested_action: str
    priority: str
    source_module: str
    status: str
    detected_at: str
    resolved_at: str | None
    outcomes: list[OutcomeOut]
    # Statuses a PATCH may move to right now; `implemented` is empty because
    # it only advances by recording an outcome.
    allowed_transitions: list[str]


class RecommendationListOut(BaseModel):
    items: list[RecommendationOut]
    total: int
    statuses: dict[str, int]
    priorities: dict[str, int]
    note: str


class ScanOut(BaseModel):
    """Result of running the rules: what was created and what was skipped."""

    created: list[RecommendationOut]
    created_count: int
    skipped_count: int
    rules: list[str]
    note: str


class RecommendationPatchIn(BaseModel):
    status: StatusLiteral


class OutcomeIn(BaseModel):
    """Record whether acting on the recommendation helped (ADR-024).

    `was_useful: null` means "not rated yet" and stays null — the summary
    never guesses. `metric_before`/`metric_after` must be given together.
    """

    was_useful: bool | None = None
    metric_name: str = Field(default="", max_length=80)
    metric_before: float | None = None
    metric_after: float | None = None
    notes: str = Field(default="", max_length=2000)


class DecisionSummaryOut(BaseModel):
    total: int
    statuses: dict[str, int]
    priorities: dict[str, int]
    outcomes_recorded: int
    rated: int
    useful: int
    usefulness_rate: float | None
    avg_metric_delta: float | None
    note: str
