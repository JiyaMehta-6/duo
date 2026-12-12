"""Pydantic schemas for the Product Management Studio (Phase 9)."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field


class EvidenceOut(BaseModel):
    """Where a backlog item's priority came from — resolved or honestly not."""

    source: Literal["manual", "analytics", "decision", "market"]
    ref: str = ""
    resolved: bool = False
    label: str | None = None
    note: str


class RiceOut(BaseModel):
    """The RICE calculation with every input visible (ADR-023)."""

    reach: float
    impact: float
    confidence: float
    effort: float
    score: float
    formula: str = "(reach x impact x confidence) / effort"


class StoryIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    acceptance_criteria: list[str] = Field(default_factory=list, min_length=1)
    status: Literal["todo", "in_progress", "done"] = "todo"


class StoryOut(BaseModel):
    id: int
    feature_request_id: int
    title: str
    description: str
    acceptance_criteria: list[str]
    status: str


class StoryPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    acceptance_criteria: list[str] | None = None
    status: Literal["todo", "in_progress", "done"] | None = None


class FeatureIn(BaseModel):
    """Create a backlog item; RICE inputs are optional with honest defaults."""

    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    source: Literal["manual", "analytics", "decision", "market"] = "manual"
    evidence_ref: str = ""
    priority: Literal["low", "medium", "high", "critical"] = "medium"
    stage: Literal["idea", "planned", "in_progress", "released", "retired"] = "idea"
    reach: float = 0
    impact: float = 1.0
    confidence: float = 0.5
    effort: float = 1.0
    roadmap_id: int | None = None
    feature_key: str | None = None
    released_on: date | None = None


class FeaturePatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    source: Literal["manual", "analytics", "decision", "market"] | None = None
    evidence_ref: str | None = None
    priority: Literal["low", "medium", "high", "critical"] | None = None
    stage: Literal["idea", "planned", "in_progress", "released", "retired"] | None = None
    reach: float | None = None
    impact: float | None = None
    confidence: float | None = None
    effort: float | None = None
    roadmap_id: int | None = None
    feature_key: str | None = None
    released_on: date | None = None


class FeatureOut(BaseModel):
    id: int
    title: str
    description: str
    source: str
    evidence: EvidenceOut
    status: str
    priority: str
    stage: str
    rice: RiceOut
    roadmap_id: int | None
    roadmap_name: str | None
    feature_key: str | None
    released_on: str | None
    stories: list[StoryOut]
    created_at: str


class BacklogListOut(BaseModel):
    items: list[FeatureOut]
    total: int
    stages: dict[str, int]
    formula: str


class MilestoneIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = ""
    status: Literal["planned", "active", "completed", "cancelled"] = "planned"
    target_date: date | None = None


class MilestonePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = None
    status: Literal["planned", "active", "completed", "cancelled"] | None = None
    target_date: date | None = None


class MilestoneOut(BaseModel):
    id: int
    name: str
    description: str
    status: str
    target_date: str | None
    feature_count: int
    total_rice: float
    features: list[dict[str, Any]]


class RoadmapListOut(BaseModel):
    milestones: list[MilestoneOut]
    unassigned_features: int


class MatrixPointOut(BaseModel):
    id: int
    title: str
    reach: float
    impact: float
    effort: float
    score: float
    stage: str
    quadrant: str


class MatrixOut(BaseModel):
    points: list[MatrixPointOut]
    median_effort: float
    median_impact: float
    note: str


class ReleaseUsageOut(BaseModel):
    """Post-release usage in the monitoring window; nulls mean 'not measured'."""

    users: int
    usage: int
    adoption_rate: float | None
    window_from: str
    window_to: str


class ReleaseOut(BaseModel):
    feature_request_id: int
    title: str
    stage: str
    feature_key: str | None
    released_on: str | None
    usage: ReleaseUsageOut | None
    note: str


class ReleasesListOut(BaseModel):
    range: dict[str, str]
    releases: list[ReleaseOut]
    note: str


class VariantIn(BaseModel):
    variant: str = Field(min_length=1, max_length=40)
    sample_size: int = Field(ge=0)
    conversion_rate: float = Field(ge=0, le=1)
    metric_value: float = 0


class ExperimentIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    hypothesis: str = ""
    primary_metric: str = "conversion"
    feature_request_id: int | None = None
    started_on: date | None = None
    variants: list[VariantIn] = Field(min_length=2)


class VariantResultIn(BaseModel):
    variant: str = Field(min_length=1, max_length=40)
    sample_size: int = Field(ge=0)
    conversion_rate: float = Field(ge=0, le=1)
    metric_value: float = 0


class ExperimentResultOut(BaseModel):
    id: int
    variant: str
    sample_size: int
    metric_value: float
    conversion_rate: float
    lift: float | None
    p_value: float | None
    is_significant: bool
    recorded_at: str


class ExperimentOut(BaseModel):
    id: int
    name: str
    hypothesis: str
    primary_metric: str
    status: str
    started_on: str | None
    ended_on: str | None
    feature_request_id: int | None
    results: list[ExperimentResultOut]
    note: str


class ExperimentsListOut(BaseModel):
    experiments: list[ExperimentOut]
