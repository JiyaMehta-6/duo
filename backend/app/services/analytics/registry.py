"""The metric registry: one definition per KPI, shared by every module.

This registry is the platform's single source of truth for what a metric
*means* (ADR-013): business intelligence, customer intelligence and the
decision engine all read the same key, label, formula and unit instead of
re-deriving a "revenue" that disagrees with everyone else's revenue.

Definitions are pure metadata — the arithmetic lives in `engine.py`, keyed by
the same metric key. B2B and B2C expose disjoint metric sets because their
tables are disjoint (ADR-007); a workspace only ever sees metrics its
business model can actually compute.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.models.enums import BusinessModel

__all__ = [
    "DIMENSIONS",
    "DEFAULT_SCORECARD",
    "GRANULARITY_LABELS",
    "Kind",
    "MetricDefinition",
    "Unit",
    "dimensions_for",
    "get_metric",
    "metrics_for",
]

Unit = Literal["currency", "count", "ratio"]
Kind = Literal["flow", "stock", "derived"]
Category = Literal["revenue", "orders", "customers", "saas", "retention"]

UNITS: tuple[str, ...] = ("currency", "count", "ratio")
KINDS: tuple[str, ...] = ("flow", "stock", "derived")


@dataclass(frozen=True)
class MetricDefinition:
    """What a metric is, in words a human and an API can share."""

    key: str
    label: str
    description: str
    formula: str
    unit: Unit
    category: Category
    kind: Kind
    models: tuple[BusinessModel, ...]
    # Dimensions this metric may be broken down by (see DIMENSIONS).
    breakdowns: tuple[str, ...] = ()

    def applies_to(self, model: BusinessModel) -> bool:
        return model in self.models


# Breakdown dimensions and the business models that have the underlying
# column. Requesting a dimension outside this list is a 422, never a guess.
DIMENSIONS: dict[str, tuple[BusinessModel, ...]] = {
    "channel": (BusinessModel.B2C,),
    "country": (BusinessModel.B2C, BusinessModel.B2B),
    "acquisition": (BusinessModel.B2C,),
    "segment": (BusinessModel.B2B,),
    "plan": (BusinessModel.B2B,),
    # Line-level only (ADR-020): the value must live on the order line for a
    # category split to be exact, so today that is `units_sold` alone.
    "category": (BusinessModel.B2C,),
}

GRANULARITY_LABELS: dict[str, str] = {
    "day": "Daily",
    "week": "Weekly",
    "month": "Monthly",
}

# What the Overview scorecard shows when the caller does not pick keys.
DEFAULT_SCORECARD: dict[BusinessModel, tuple[str, ...]] = {
    BusinessModel.B2C: ("revenue", "orders", "aov", "active_customers"),
    BusinessModel.B2B: ("mrr", "arr", "new_accounts", "churn_rate"),
}

_B2C = (BusinessModel.B2C,)
_B2B = (BusinessModel.B2B,)

_METRICS: tuple[MetricDefinition, ...] = (
    # ---------------------------------------------------------------- B2C
    MetricDefinition(
        key="revenue",
        label="Revenue",
        description="Net revenue from paid orders in the period, excluding tax.",
        formula="Σ (total − tax) over orders with status 'paid'",
        unit="currency",
        category="revenue",
        kind="flow",
        models=_B2C,
        breakdowns=("channel", "country"),
    ),
    MetricDefinition(
        key="orders",
        label="Orders",
        description="Number of paid orders in the period.",
        formula="count(orders with status 'paid')",
        unit="count",
        category="orders",
        kind="flow",
        models=_B2C,
        breakdowns=("channel", "country"),
    ),
    MetricDefinition(
        key="aov",
        label="Average order value",
        description="Revenue per paid order; null when there are no orders.",
        formula="revenue ÷ orders",
        unit="currency",
        category="orders",
        kind="derived",
        models=_B2C,
        breakdowns=("channel", "country"),
    ),
    MetricDefinition(
        key="gross_margin",
        label="Gross margin",
        description="Revenue minus cost of goods sold for paid orders.",
        formula="Σ (total − tax − cost_total) over orders with status 'paid'",
        unit="currency",
        category="revenue",
        kind="flow",
        models=_B2C,
        breakdowns=("channel", "country"),
    ),
    MetricDefinition(
        key="margin_rate",
        label="Margin rate",
        description="Gross margin as a share of revenue; null without revenue.",
        formula="gross_margin ÷ revenue",
        unit="ratio",
        category="revenue",
        kind="derived",
        models=_B2C,
        breakdowns=("channel", "country"),
    ),
    MetricDefinition(
        key="cogs",
        label="Cost of goods sold",
        description="Product cost of the paid orders in the period.",
        formula="Σ cost_total over orders with status 'paid'",
        unit="currency",
        category="revenue",
        kind="flow",
        models=_B2C,
        breakdowns=("channel", "country"),
    ),
    MetricDefinition(
        key="refunds",
        label="Refunds",
        description="Value of refunded orders in the period, excluding tax.",
        formula="Σ (total − tax) over orders with status 'refunded'",
        unit="currency",
        category="revenue",
        kind="flow",
        models=_B2C,
        breakdowns=("channel", "country"),
    ),
    MetricDefinition(
        key="refund_rate",
        label="Refund rate",
        description="Refunded value as a share of all settled value; null when "
        "nothing was refunded or paid.",
        formula="refunds ÷ (revenue + refunds)",
        unit="ratio",
        category="revenue",
        kind="derived",
        models=_B2C,
        breakdowns=("channel", "country"),
    ),
    MetricDefinition(
        key="net_revenue",
        label="Net revenue",
        description="Revenue kept after refunds: what was actually settled.",
        formula="revenue − refunds",
        unit="currency",
        category="revenue",
        kind="derived",
        models=_B2C,
        breakdowns=("channel", "country"),
    ),
    MetricDefinition(
        key="units_sold",
        label="Units sold",
        description="Total product units across paid order lines.",
        formula="Σ transaction_items.quantity over paid orders",
        unit="count",
        category="orders",
        kind="flow",
        models=_B2C,
        breakdowns=("channel", "country", "category"),
    ),
    MetricDefinition(
        key="active_customers",
        label="Active customers",
        description="Distinct customers who placed a paid order in the period.",
        formula="count(distinct customer_id over paid orders)",
        unit="count",
        category="customers",
        kind="flow",
        models=_B2C,
        breakdowns=("channel", "country"),
    ),
    MetricDefinition(
        key="new_customers",
        label="New customers",
        description="Customers acquired in the period (by acquisition date).",
        formula="count(customers with acquisition_date in period)",
        unit="count",
        category="customers",
        kind="flow",
        models=_B2C,
        breakdowns=("country", "acquisition"),
    ),
    MetricDefinition(
        key="customers_total",
        label="Total customers",
        description="Customers acquired up to the end of each period.",
        formula="count(customers with acquisition_date ≤ period end)",
        unit="count",
        category="customers",
        kind="stock",
        models=_B2C,
        breakdowns=("country", "acquisition"),
    ),
    # ---------------------------------------------------------------- B2B
    MetricDefinition(
        key="mrr",
        label="MRR",
        description="Monthly recurring revenue from live subscriptions at each "
        "period end (trials excluded).",
        formula="Σ mrr_amount of subscriptions active at period end "
        "(status active/past_due, started ≤ D, not ended)",
        unit="currency",
        category="saas",
        kind="stock",
        models=_B2B,
        breakdowns=("segment", "country", "plan"),
    ),
    MetricDefinition(
        key="arr",
        label="ARR",
        description="Annualised recurring revenue at each period end.",
        formula="mrr × 12",
        unit="currency",
        category="saas",
        kind="stock",
        models=_B2B,
        breakdowns=("segment", "country", "plan"),
    ),
    MetricDefinition(
        key="active_subscriptions",
        label="Active subscriptions",
        description="Live paid subscriptions at each period end.",
        formula="count(subscriptions active at period end)",
        unit="count",
        category="saas",
        kind="stock",
        models=_B2B,
        breakdowns=("segment", "country", "plan"),
    ),
    MetricDefinition(
        key="seats",
        label="Seats",
        description="Licensed seats across live subscriptions at period end.",
        formula="Σ seats of subscriptions active at period end",
        unit="count",
        category="saas",
        kind="stock",
        models=_B2B,
        breakdowns=("segment", "plan"),
    ),
    MetricDefinition(
        key="new_accounts",
        label="New accounts",
        description="Accounts acquired in the period.",
        formula="count(accounts with acquired_on in period)",
        unit="count",
        category="customers",
        kind="flow",
        models=_B2B,
        breakdowns=("segment", "country"),
    ),
    MetricDefinition(
        key="churned_accounts",
        label="Churned accounts",
        description="Accounts that churned in the period.",
        formula="count(accounts with churned_on in period)",
        unit="count",
        category="retention",
        kind="flow",
        models=_B2B,
        breakdowns=("segment", "country"),
    ),
    MetricDefinition(
        key="net_new_accounts",
        label="Net new accounts",
        description="Accounts gained minus accounts churned in the period.",
        formula="new_accounts − churned_accounts",
        unit="count",
        category="customers",
        kind="derived",
        models=_B2B,
        breakdowns=("segment", "country"),
    ),
    MetricDefinition(
        key="churn_rate",
        label="Account churn rate",
        description="Share of the accounts live during the period that churned "
        "in it; null when no account was at risk.",
        formula="churned_accounts ÷ accounts live during the period",
        unit="ratio",
        category="retention",
        kind="derived",
        models=_B2B,
        breakdowns=("segment", "country"),
    ),
)

REGISTRY: dict[str, MetricDefinition] = {metric.key: metric for metric in _METRICS}


def get_metric(key: str) -> MetricDefinition | None:
    """Look up a metric by key; `None` when it does not exist."""
    return REGISTRY.get(key)


def metrics_for(model: BusinessModel) -> list[MetricDefinition]:
    """Every metric computable for a business model, in catalog order."""
    return [metric for metric in _METRICS if metric.applies_to(model)]


def dimensions_for(model: BusinessModel) -> list[str]:
    """Breakdown dimensions available for a business model."""
    return [name for name, models in DIMENSIONS.items() if model in models]
