"""Canonical field registry: what each dataset kind is allowed to contain.

Data Studio maps arbitrary source columns onto these fields so that downstream
modules (the shared analytics engine in Phase 3 and everything after it) can
rely on stable names and types instead of guessing from whatever a CSV was
called this week.

`custom` datasets have no canonical fields: every source column is kept under a
normalised name of the user's choosing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.models.enums import DatasetKind

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


@dataclass(frozen=True)
class CanonicalField:
    """One standard field of a dataset kind."""

    name: str
    label: str
    type: str  # integer | number | boolean | date | datetime | string
    required: bool = False
    aliases: tuple[str, ...] = field(default=())
    description: str = ""


def normalize_key(text: str) -> str:
    """`"Customer ID"` → `"customer_id"`; the basis for header matching."""
    return _NON_ALNUM.sub("_", text.strip().lower()).strip("_")


def snake_case(text: str) -> str:
    """Free-form target name for columns outside the registry."""
    return normalize_key(text) or "column"


# --------------------------------------------------------------------------- #
# Registries                                                                  #
# --------------------------------------------------------------------------- #

_CUSTOMERS = (
    CanonicalField(
        "customer_id", "Customer ID", "string", True,
        ("id", "customer", "customer_number", "customer_no", "external_id", "client_id",
         "client_code", "uid"),
        "Stable identifier for the customer.",
    ),
    CanonicalField("email", "Email", "string", False, ("email_address", "mail", "e_mail")),
    CanonicalField("full_name", "Full name", "string", False, ("name", "customer_name")),
    CanonicalField("first_name", "First name", "string", False, ("given_name", "forename")),
    CanonicalField("last_name", "Last name", "string", False, ("surname", "family_name")),
    CanonicalField("segment", "Segment", "string", False, ("tier", "group", "cohort")),
    CanonicalField("country", "Country", "string", False, ("country_code", "nation")),
    CanonicalField(
        "acquisition_channel", "Acquisition channel", "string", False,
        ("channel", "source", "acquisition_source", "utm_source", "marketing_channel"),
    ),
    CanonicalField(
        "registered_at", "Registered at", "datetime", False,
        ("created_at", "signup_date", "registration_date", "joined_at", "acquisition_date"),
    ),
    CanonicalField(
        "lifetime_value", "Lifetime value", "number", False,
        ("ltv", "total_spend", "revenue", "total_revenue"),
    ),
)

_PRODUCTS = (
    CanonicalField(
        "product_id", "Product ID", "string", True,
        ("id", "sku", "product_code", "product_sku"),
    ),
    CanonicalField("name", "Name", "string", True, ("title", "product_name")),
    CanonicalField("category", "Category", "string", False, ("product_category",)),
    CanonicalField("subcategory", "Sub-category", "string", False, ("sub_category", "subgroup")),
    CanonicalField("price", "Price", "number", True, ("unit_price", "list_price", "msrp")),
    CanonicalField("cost", "Cost", "number", False, ("unit_cost", "cost_price")),
    CanonicalField(
        "launched_at", "Launched at", "date", False,
        ("launched_on", "created_at", "release_date", "available_from"),
    ),
    CanonicalField("is_active", "Active", "boolean", False, ("active", "enabled", "published")),
)

_TRANSACTIONS = (
    CanonicalField(
        "transaction_id", "Transaction ID", "string", True,
        ("id", "order_number", "order_id", "order_no", "invoice_number", "receipt_id"),
    ),
    CanonicalField(
        "customer_id", "Customer ID", "string", True,
        ("customer_ref", "customer", "client_id", "user_id", "buyer_id"),
    ),
    CanonicalField(
        "amount", "Amount", "number", True,
        ("total", "total_amount", "order_total", "grand_total", "amount_due"),
    ),
    CanonicalField("currency", "Currency", "string", False, ("currency_code", "ccy")),
    CanonicalField("status", "Status", "string", False, ("order_status", "state")),
    CanonicalField(
        "ordered_at", "Ordered at", "datetime", True,
        ("ordered_on", "order_date", "created_at", "purchased_at", "timestamp", "date"),
    ),
    CanonicalField("channel", "Channel", "string", False, ("source", "order_channel")),
    CanonicalField("quantity", "Quantity", "integer", False, ("qty", "units")),
    CanonicalField("unit_price", "Unit price", "number", False, ("price",)),
)

_ACCOUNTS = (
    CanonicalField(
        "account_id", "Account ID", "string", True,
        ("id", "external_id", "account_ref", "company_id", "org_id", "tenant_id"),
    ),
    CanonicalField(
        "name", "Name", "string", True,
        ("company", "company_name", "account_name", "organization", "organisation"),
    ),
    CanonicalField("segment", "Segment", "string", False, ("tier", "size", "plan_tier")),
    CanonicalField("industry", "Industry", "string", False, ("sector", "vertical")),
    CanonicalField("country", "Country", "string", False, ("country_code", "region")),
    CanonicalField(
        "owner_email", "Owner email", "string", False,
        ("owner", "account_owner", "csm_email", "am_email"),
    ),
    CanonicalField("status", "Status", "string", False, ("account_status", "state")),
    CanonicalField(
        "created_at", "Created at", "datetime", False,
        ("acquired_on", "created_date", "signup_date", "started_at"),
    ),
    CanonicalField("churned_at", "Churned at", "date", False, ("churned_on", "churn_date")),
)

_SUBSCRIPTIONS = (
    CanonicalField(
        "subscription_id", "Subscription ID", "string", True, ("id", "sub_id", "subscription"),
    ),
    CanonicalField(
        "account_id", "Account ID", "string", True,
        ("account_ref", "external_id", "company_id", "customer_id"),
    ),
    CanonicalField("plan", "Plan", "string", False, ("plan_name", "tier", "sku")),
    CanonicalField("mrr", "MRR", "number", False, ("mrr_amount", "monthly_revenue", "amount")),
    CanonicalField("seats", "Seats", "integer", False, ("seats_count", "licenses", "licenses_count")),
    CanonicalField("status", "Status", "string", True, ("state", "subscription_status")),
    CanonicalField(
        "started_at", "Started at", "date", True,
        ("started_on", "start_date", "created_at", "activated_at"),
    ),
    CanonicalField(
        "renewal_at", "Renewal at", "date", False, ("renewal_on", "renewal_date", "next_billing")
    ),
    CanonicalField("ended_at", "Ended at", "date", False, ("ended_on", "cancelled_at", "end_date")),
    CanonicalField(
        "billing_period", "Billing period", "string", False, ("interval", "billing_cycle", "period")
    ),
)

_EVENTS = (
    CanonicalField("event_id", "Event ID", "string", False, ("id",)),
    CanonicalField("event_type", "Event type", "string", True, ("type", "name", "event_name")),
    CanonicalField(
        "occurred_at", "Occurred at", "datetime", True,
        ("timestamp", "event_time", "created_at", "time", "occurred_on"),
    ),
    CanonicalField(
        "user_id", "User ID", "string", False,
        ("customer_ref", "customer_id", "user_ref", "account_ref", "account_id", "subject_id"),
    ),
    CanonicalField("feature_key", "Feature key", "string", False, ("feature", "feature_name")),
    CanonicalField("session_id", "Session ID", "string", False, ("session",)),
    CanonicalField("source", "Source", "string", False, ("channel", "platform")),
    CanonicalField("value", "Value", "number", False, ("amount", "revenue")),
)

_COMPETITORS = (
    CanonicalField("competitor_id", "Competitor ID", "string", True, ("id", "slug")),
    CanonicalField("name", "Name", "string", True, ("company", "competitor")),
    CanonicalField("website", "Website", "string", False, ("url", "domain")),
    CanonicalField("category", "Category", "string", False, ("segment", "market")),
    CanonicalField("notes", "Notes", "string", False, ("description", "summary")),
    CanonicalField("tracked_at", "Tracked at", "date", False, ("created_at", "added_on")),
)

_FEATURES = (
    CanonicalField("feature_id", "Feature ID", "string", True, ("id", "key", "feature_key")),
    CanonicalField("name", "Name", "string", True, ("title", "feature_name")),
    CanonicalField("module", "Module", "string", False, ("area", "group", "team")),
    CanonicalField("stage", "Stage", "string", False, ("status", "state")),
    CanonicalField("created_at", "Created at", "datetime", False, ("added_on", "start_date")),
)

CANONICAL_FIELDS: dict[DatasetKind, tuple[CanonicalField, ...]] = {
    DatasetKind.CUSTOMERS: _CUSTOMERS,
    DatasetKind.PRODUCTS: _PRODUCTS,
    DatasetKind.TRANSACTIONS: _TRANSACTIONS,
    DatasetKind.ACCOUNTS: _ACCOUNTS,
    DatasetKind.SUBSCRIPTIONS: _SUBSCRIPTIONS,
    DatasetKind.EVENTS: _EVENTS,
    DatasetKind.COMPETITORS: _COMPETITORS,
    DatasetKind.FEATURES: _FEATURES,
    DatasetKind.CUSTOM: (),
}

KIND_LABELS: dict[DatasetKind, str] = {
    DatasetKind.CUSTOMERS: "B2C customers",
    DatasetKind.PRODUCTS: "Products",
    DatasetKind.TRANSACTIONS: "Transactions / orders",
    DatasetKind.ACCOUNTS: "B2B accounts",
    DatasetKind.SUBSCRIPTIONS: "Subscriptions",
    DatasetKind.EVENTS: "Events",
    DatasetKind.COMPETITORS: "Competitors",
    DatasetKind.FEATURES: "Features",
    DatasetKind.CUSTOM: "Custom (free-form columns)",
}


def fields_for(kind: DatasetKind) -> tuple[CanonicalField, ...]:
    """Canonical fields of a kind (empty for `custom`)."""
    return CANONICAL_FIELDS.get(kind, ())


def find_field(kind: DatasetKind, name: str) -> CanonicalField | None:
    """Look up a canonical field by its exact name."""
    for canonical in fields_for(kind):
        if canonical.name == name:
            return canonical
    return None


def suggest_mapping(kind: DatasetKind, columns: list[str]) -> dict[str, str]:
    """Pre-fill `source column -> target field` from header names.

    Matching is exact after normalisation (`Customer ID` → `customer_id`) and
    via the explicit alias table, so it is predictable rather than fuzzy: a
    column the registry does not recognise is left unmapped for the user to
    decide instead of being attached to a field it only resembles.
    """
    if not fields_for(kind):
        return {column: snake_case(column) for column in columns}

    lookup: dict[str, str] = {}
    for canonical in fields_for(kind):
        lookup.setdefault(normalize_key(canonical.name), canonical.name)
        for alias in canonical.aliases:
            lookup.setdefault(normalize_key(alias), canonical.name)

    used: set[str] = set()
    mapping: dict[str, str] = {}
    for column in columns:
        target = lookup.get(normalize_key(column))
        if target is None or target in used:
            mapping[column] = ""
        else:
            mapping[column] = target
            used.add(target)
    return mapping
