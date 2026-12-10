"""Response models for the Customer Intelligence endpoints (Phase 5)."""

from __future__ import annotations

from pydantic import BaseModel, Field

__all__ = [
    "AccountHealthListOut",
    "AccountHealthOut",
    "CohortCellOut",
    "CohortOut",
    "CohortRowOut",
    "CustomerValueOut",
    "RfmCustomerOut",
    "RfmOut",
    "RfmSegmentOut",
]


class RfmCustomerOut(BaseModel):
    """One buyer's raw RFM inputs, 1–5 scores and derived segment."""

    id: int
    label: str = Field(description="Email (B2C buyer)")
    recency_days: int = Field(description="Days between the range end and the last paid order")
    frequency: int = Field(description="Paid orders in the range")
    monetary: float = Field(description="Revenue (total − tax) of those orders")
    r: int = Field(ge=1, le=5)
    f: int = Field(ge=1, le=5)
    m: int = Field(ge=1, le=5)
    segment: str


class RfmSegmentOut(BaseModel):
    key: str
    label: str
    customers: int
    share: float = Field(description="Share of scored buyers, 0–1")


class RfmOut(BaseModel):
    range: dict[str, str]
    total_buyers: int = Field(description="Buyers with ≥1 paid order in the range")
    customers: list[RfmCustomerOut]
    segments: list[RfmSegmentOut]


class CohortCellOut(BaseModel):
    offset: int = Field(description="Months after the cohort's first-purchase month")
    active: int = Field(description="Cohort members with a paid order in that month")
    retention: float = Field(description="active ÷ cohort size, 0–1")


class CohortRowOut(BaseModel):
    cohort: str = Field(description="First-purchase month, YYYY-MM")
    size: int
    periods: list[CohortCellOut]


class CohortOut(BaseModel):
    range: dict[str, str]
    cohorts: list[CohortRowOut]


class CustomerValueOut(BaseModel):
    """Historical value of the buyers active in the range — never a forecast."""

    range: dict[str, str]
    paying_customers: int
    new_customers: int = Field(description="First paid order ever, inside the range")
    orders: int
    revenue: float
    revenue_per_customer: float | None = Field(
        description="Historical CLV proxy: revenue ÷ paying customers"
    )
    avg_orders_per_customer: float | None
    repeat_rate: float | None = Field(description="Share of buyers with ≥2 paid orders")
    avg_lifespan_days: float | None = Field(description="Mean first→last order days")
    cac: float | None = Field(
        description="Always null: DUO stores no marketing spend to divide by"
    )
    note: str


class AccountHealthOut(BaseModel):
    id: int
    name: str
    segment: str
    status: str
    health: str = Field(description="churned | trial | renewal_due | active")
    mrr: float
    seats: int
    tenure_days: int | None
    renewal_on: str | None = Field(description="Nearest live renewal, ISO date")
    flags: list[str]


class AccountHealthListOut(BaseModel):
    range: dict[str, str]
    total_mrr: float
    accounts: list[AccountHealthOut]
