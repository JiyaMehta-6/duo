"""Response models for the Business Intelligence endpoints (Phase 4)."""

from __future__ import annotations

from pydantic import BaseModel, Field

__all__ = ["PnlOut", "PnlRowOut", "RankedItemOut", "RankedReportOut"]


class PnlRowOut(BaseModel):
    """One statement line with its value and previous-period comparison."""

    key: str
    label: str
    unit: str
    value: float | None
    previous: float | None
    change: float | None
    change_pct: float | None


class PnlOut(BaseModel):
    """Model-aware profit & loss (B2C) or MRR waterfall (B2B)."""

    business_model: str
    range: dict[str, str] = Field(description="{'from': ISO date, 'to': ISO date}")
    rows: list[PnlRowOut]


class RankedItemOut(BaseModel):
    """One row of a ranked contribution report (product, account, …)."""

    key: str
    label: str
    value: float
    share: float = Field(description="Share of the total, 0–1")


class RankedReportOut(BaseModel):
    range: dict[str, str]
    total: float
    items: list[RankedItemOut]
