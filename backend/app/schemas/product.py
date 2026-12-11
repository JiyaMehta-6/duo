"""Response models for the Product Intelligence endpoints (Phase 6)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.customers import CohortRowOut

__all__ = [
    "EngagementOut",
    "FeatureAdoptionOut",
    "FeatureUsageOut",
    "FunnelOut",
    "FunnelStepOut",
    "ProductRetentionOut",
    "SessionStatsOut",
]


class EngagementOut(BaseModel):
    """DAU/WAU/MAU, engagement and activation — all counted from events."""

    range: dict[str, str]
    events: int
    active_subjects: int = Field(description="Distinct customers/accounts/refs with an event")
    total_subjects: int = Field(description="Customers (B2C) or non-prospect accounts (B2B)")
    avg_dau: float = Field(description="Mean distinct subjects per day, zero days included")
    peak_dau: int
    wau: int = Field(description="Distinct subjects in the last 7 days ending at `to`")
    mau: int = Field(description="Distinct subjects in the last 30 days ending at `to`")
    stickiness: float | None = Field(description="avg_dau ÷ mau, null when mau is 0")
    engagement_rate: float | None = Field(description="active ÷ total subjects, null when 0")
    signup_subjects: int = Field(description="Subjects whose first event ever was `signup`")
    activated_subjects: int = Field(description="…and who did something after signing up")
    activation_rate: float | None = Field(description="activated ÷ signup subjects, null if none")


class FunnelStepOut(BaseModel):
    key: str
    subjects: int
    conversion: float | None = Field(description="Share of the previous step, null if 0")
    overall: float | None = Field(description="Share of step 1, null if 0")


class FunnelOut(BaseModel):
    range: dict[str, str]
    steps: list[FunnelStepOut]


class FeatureUsageOut(BaseModel):
    key: str
    name: str
    accounts: int = Field(description="Distinct accounts that used the feature in range")
    usage: int = Field(description="Σ usage_count over those events")
    adoption_rate: float | None = Field(description="accounts ÷ total accounts, null if 0")


class FeatureAdoptionOut(BaseModel):
    range: dict[str, str]
    total_accounts: int
    features: list[FeatureUsageOut]


class SessionStatsOut(BaseModel):
    sessions: int = Field(description="Distinct non-null session ids in range")
    events_per_session: float | None
    sessions_per_subject: float | None


class ProductRetentionOut(BaseModel):
    """Weekly event-based retention plus session statistics."""

    range: dict[str, str]
    sessions: SessionStatsOut
    retention: list[CohortRowOut] = Field(
        description="Weekly first-event cohorts, one row per week"
    )
