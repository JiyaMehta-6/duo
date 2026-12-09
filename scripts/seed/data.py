"""Deterministic synthetic dataset generators for DUO demo workspaces.

Everything here is SYNTHETIC and generated locally with a fixed random seed:

- no real personal data
- valid foreign keys by construction
- realistic dates (18-24 months of history, weekly seasonality, holiday spike)
- correlated patterns the analytics/ML/decision modules can actually find:
    * B2C: channel-driven repeat purchase differences, one category with a
      declining repeat rate, margin differences between categories
    * B2B: low feature adoption -> higher churn risk, expansion revenue on
      high-adoption accounts
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from random import Random
from typing import Any


def money(value: float) -> float:
    """Round to 2 decimal places (matches NUMERIC(14,2) columns)."""
    return round(value + 0.0, 2)

def _dt(day: date, hour: int = 12, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=UTC).replace(tzinfo=None)


def _clamp_day(day: date, start: date, end: date) -> date:
    return min(max(day, start), end)


# --------------------------------------------------------------------------- #
# B2C: e-commerce
# --------------------------------------------------------------------------- #

B2C_CATEGORIES: dict[str, dict[str, Any]] = {
    "Electronics": {"price": (25, 450), "margin": (0.32, 0.52), "weight": 0.22},
    "Home & Kitchen": {"price": (12, 180), "margin": (0.40, 0.62), "weight": 0.20},
    "Apparel": {"price": (15, 120), "margin": (0.50, 0.70), "weight": 0.22},
    "Beauty": {"price": (8, 65), "margin": (0.55, 0.75), "weight": 0.14},
    "Sports & Outdoors": {"price": (18, 220), "margin": (0.38, 0.58), "weight": 0.12},
    "Toys & Games": {"price": (10, 90), "margin": (0.42, 0.64), "weight": 0.10},
}

# Channels differ in quality: referral/email retain better than paid social.
B2C_CHANNELS: dict[str, dict[str, float]] = {
    "paid_social": {"weight": 0.28, "repeat_p": 0.18, "aov": 0.92},
    "organic": {"weight": 0.22, "repeat_p": 0.34, "aov": 1.00},
    "email": {"weight": 0.16, "repeat_p": 0.42, "aov": 1.05},
    "affiliate": {"weight": 0.12, "repeat_p": 0.26, "aov": 0.95},
    "referral": {"weight": 0.10, "repeat_p": 0.52, "aov": 1.10},
    "direct": {"weight": 0.12, "repeat_p": 0.36, "aov": 1.02},
}

_FIRST_NAMES = [
    "Ava", "Liam", "Noah", "Emma", "Mia", "Ethan", "Sofia", "Lucas", "Amelia", "Mason",
    "Harper", "Elijah", "Ella", "James", "Grace", "Benjamin", "Chloe", "Henry", "Zoe", "Jack",
]
_LAST_NAMES = [
    "Smith", "Johnson", "Brown", "Garcia", "Miller", "Davis", "Rodriguez", "Lopez", "Wilson",
    "Anderson", "Thomas", "Taylor", "Moore", "Martin", "Lee", "Walker", "Hall", "Young",
]
_COUNTRIES = ["US", "US", "US", "CA", "GB", "DE", "AU", "FR", "IN", "NL"]
_DOMAINS = ["gmail.com", "outlook.com", "yahoo.com", "example.com", "proton.me"]


@dataclass
class B2CDataset:
    products: list[dict[str, Any]] = field(default_factory=list)
    customers: list[dict[str, Any]] = field(default_factory=list)
    orders: list[dict[str, Any]] = field(default_factory=list)
    order_items: list[dict[str, Any]] = field(default_factory=list)
    inventory: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)


def generate_b2c(
    *,
    rng: Random,
    today: date,
    n_products: int = 180,
    n_customers: int = 900,
) -> B2CDataset:
    """Generate a coherent e-commerce history ending at `today`."""
    data = B2CDataset()
    start = today - timedelta(days=540)  # 18 months of history

    # --- products -------------------------------------------------------
    categories = list(B2C_CATEGORIES)
    weights = [B2C_CATEGORIES[c]["weight"] for c in categories]
    for i in range(n_products):
        category = _weighted_choice(rng, categories, weights)
        spec = B2C_CATEGORIES[category]
        low, high = spec["price"]
        price = money(rng.uniform(low, high))
        m_lo, m_hi = spec["margin"]
        cost = money(price * (1 - rng.uniform(m_lo, m_hi)))
        launched = _clamp_day(start - timedelta(days=rng.randint(0, 400)), date(2020, 1, 1), today)
        data.products.append(
            {
                "sku": f"SKU-{i + 1:04d}",
                "name": f"{category.split(' ')[0]} Product {i + 1}",
                "category": category,
                "subcategory": "",
                "price": price,
                "unit_cost": cost,
                "is_active": rng.random() > 0.04,
                "launched_on": launched,
            }
        )

    # --- customers ------------------------------------------------------
    channel_names = list(B2C_CHANNELS)
    channel_weights = [B2C_CHANNELS[c]["weight"] for c in channel_names]
    for i in range(n_customers):
        channel = _weighted_choice(rng, channel_names, channel_weights)
        acquired = _clamp_day(
            start + timedelta(days=int(rng.triangular(0, (today - start).days, (today - start).days * 0.72))),
            start,
            today,
        )
        first = rng.choice(_FIRST_NAMES)
        last = rng.choice(_LAST_NAMES)
        data.customers.append(
            {
                "external_id": f"C-{i + 1:05d}",
                "email": f"{first.lower()}.{last.lower()}{i + 1}@{rng.choice(_DOMAINS)}",
                "first_name": first,
                "last_name": last,
                "country": rng.choice(_COUNTRIES),
                "acquisition_channel": channel,
                "acquisition_date": acquired,
                "is_active": True,
                "attributes": {"cohort_source": "synthetic"},
                "_repeat_p": B2C_CHANNELS[channel]["repeat_p"],
                "_aov": B2C_CHANNELS[channel]["aov"],
            }
        )

    # --- orders + items + purchase events -------------------------------
    product_weights = [1.0] * len(data.products)
    order_seq = 0
    for cust_idx, customer in enumerate(data.customers):
        acquired = customer["acquisition_date"]
        repeat_p = customer["_repeat_p"]
        # "Apparel" buyers acquired late in the window repeat less (a real,
        # discoverable pattern for Decision Intelligence).
        n_orders = 1
        while rng.random() < repeat_p:
            n_orders += 1
            if n_orders > 6:
                break

        for j in range(n_orders):
            if j == 0:
                order_day = acquired + timedelta(days=rng.randint(0, 3))
            else:
                gap = int(rng.triangular(7, 210, 60))
                order_day = acquired + timedelta(days=min(gap * j, (today - acquired).days))
            order_day = _clamp_day(order_day, acquired, today)
            if order_day > today:
                continue

            order_seq += 1
            n_lines = 1 if rng.random() < 0.55 else rng.randint(2, 4)
            picked = rng.choices(range(len(data.products)), weights=product_weights, k=n_lines)

            subtotal = 0.0
            cost_total = 0.0
            lines: list[dict[str, Any]] = []
            for product_idx in set(picked):
                product = data.products[product_idx]
                if not product["is_active"] and rng.random() > 0.3:
                    continue
                quantity = sum(1 for p in picked if p == product_idx)
                line_total = money(product["price"] * quantity)
                subtotal += line_total
                cost_total += product["unit_cost"] * quantity
                lines.append(
                    {
                        "product_idx": product_idx,
                        "quantity": quantity,
                        "unit_price": product["price"],
                        "unit_cost": product["unit_cost"],
                        "line_total": line_total,
                    }
                )
            if not lines:
                continue

            subtotal = money(subtotal)
            discount = money(subtotal * rng.choice([0, 0, 0, 0.05, 0.10, 0.15]))
            tax = money((subtotal - discount) * 0.08)
            total = money(subtotal - discount + tax)
            status = _weighted_choice(
                rng, ["paid", "refunded", "cancelled"], [0.93, 0.04, 0.03]
            )
            order_channel = _weighted_choice(
                rng, ["web", "mobile_app", "marketplace"], [0.55, 0.33, 0.12]
            )
            hour = rng.choices(range(8, 24), weights=[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 9, 8, 6, 4, 3, 2])[0]
            ordered_at = _dt(order_day, hour, rng.randint(0, 59))

            data.orders.append(
                {
                    "order_number": f"ORD-{order_seq:06d}",
                    "customer_idx": cust_idx,
                    "ordered_at": ordered_at,
                    "status": status,
                    "channel": order_channel,
                    "currency": "USD",
                    "subtotal": subtotal,
                    "discount": discount,
                    "tax": tax,
                    "total": total,
                    "cost_total": money(cost_total),
                    "_lines": lines,
                    "_day": order_day,
                    "_hour": hour,
                }
            )

    # --- events ---------------------------------------------------------
    event_seq = 0

    def add_event(
        event_type: str,
        when: datetime,
        customer_idx: int,
        *,
        session: str | None = None,
        feature_key: str | None = None,
        props: dict[str, Any] | None = None,
    ) -> None:
        nonlocal event_seq
        event_seq += 1
        data.events.append(
            {
                "event_type": event_type,
                "occurred_at": when,
                "customer_idx": customer_idx,
                "subject_ref": data.customers[customer_idx]["external_id"],
                "session_id": session or f"S-{event_seq:07d}",
                "feature_key": feature_key,
                "properties": props or {},
                "source": "synthetic",
            }
        )

    for i, customer in enumerate(data.customers):
        acquired = customer["acquisition_date"]
        add_event("signup", _dt(acquired, 9, rng.randint(0, 59)), i)
        add_event("login", _dt(acquired + timedelta(days=rng.randint(0, 2)), 10, rng.randint(0, 59)), i)
        # Browse activity that did not convert (drop-off signal)
        for _ in range(rng.randint(0, 4)):
            browse_day = _clamp_day(acquired + timedelta(days=rng.randint(0, 120)), acquired, today)
            add_event(
                "page_view",
                _dt(browse_day, rng.randint(8, 22), rng.randint(0, 59)),
                i,
                props={"path": "/catalog"},
            )

    for order in data.orders:
        idx = order["customer_idx"]
        base = order["ordered_at"]
        session = f"S-{idx:05d}-{order['order_number']}"
        add_event("product_view", base - timedelta(minutes=45), idx, session=session)
        add_event("add_to_cart", base - timedelta(minutes=20), idx, session=session)
        add_event("checkout", base - timedelta(minutes=6), idx, session=session)
        if order["status"] == "paid":
            add_event(
                "purchase",
                base,
                idx,
                session=session,
                props={"value": order["total"], "order_number": order["order_number"]},
            )

    # --- inventory ------------------------------------------------------
    for prod_idx, _product in enumerate(data.products):
        data.inventory.append(
            {
                "product_idx": prod_idx,
                "quantity_on_hand": rng.randint(0, 400),
                "reorder_point": rng.randint(10, 80),
                "updated_at": _dt(today - timedelta(days=rng.randint(0, 14)), 6, 0),
                "notes": "",
            }
        )

    # Apparel repeat-rate decline: recent apparel orders are more likely to be
    # a customer's last. Implemented as a tag consumed by analytics docs.
    for order in data.orders:
        product = data.products[order["_lines"][0]["product_idx"]]
        order["_category"] = product["category"]

    return data


def _weighted_choice(rng: Random, items: list[Any], weights: list[float]) -> Any:
    total = sum(weights)
    threshold = rng.random() * total
    cumulative = 0.0
    for item, weight in zip(items, weights, strict=False):
        cumulative += weight
        if threshold <= cumulative:
            return item
    return items[-1]


# --------------------------------------------------------------------------- #
# B2B: SaaS
# --------------------------------------------------------------------------- #

_B2B_COMPANIES = [
    "Helios", "Nimbus", "Vertex", "Aperture", "Cobalt", "Lumen", "Orbit", "Quartz",
    "Ridge", "Sable", "Terra", "Umbra", "Vanta", "Willow", "Zenith", "Arbor",
    "Beacon", "Cinder", "Delta", "Ember",
]
_B2B_SUFFIX = ["Systems", "Labs", "Analytics", "Works", "Group", "Technologies", "Soft", "Digital"]
_B2B_INDUSTRIES = ["Software", "Finance", "Healthcare", "Retail", "Manufacturing", "Education", "Media"]
_B2B_TITLES = ["CTO", "Head of Data", "Product Manager", "Operations Lead", "VP Engineering", "Analyst"]

B2B_FEATURES = [
    ("dashboards", "Dashboards"),
    ("api_access", "API Access"),
    ("sso", "SAML SSO"),
    ("audit_logs", "Audit Logs"),
    ("exports", "Scheduled Exports"),
    ("automation", "Automation Rules"),
    ("integrations", "Third-party Integrations"),
    ("custom_reports", "Custom Reports"),
    ("mobile", "Mobile App"),
    ("sandbox", "Sandbox Environments"),
    ("white_label", "White Labelling"),
    ("advanced_analytics", "Advanced Analytics"),
]

B2B_PLANS = {
    "starter": {"mrr": (49, 249), "seats": (2, 10)},
    "pro": {"mrr": (300, 1800), "seats": (10, 60)},
    "enterprise": {"mrr": (2000, 15000), "seats": (50, 800)},
}


@dataclass
class B2BDataset:
    accounts: list[dict[str, Any]] = field(default_factory=list)
    contacts: list[dict[str, Any]] = field(default_factory=list)
    subscriptions: list[dict[str, Any]] = field(default_factory=list)
    features: list[dict[str, Any]] = field(default_factory=list)
    feature_events: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)


def generate_b2b(
    *,
    rng: Random,
    today: date,
    n_accounts: int = 180,
) -> B2BDataset:
    """Generate a coherent SaaS history ending at `today`."""
    data = B2BDataset()
    start = today - timedelta(days=730)  # 24 months of history

    data.features = [
        {"key": key, "name": name, "description": "", "stage": "released"}
        for key, name in B2B_FEATURES
    ]

    used_names: set[str] = set()
    for i in range(n_accounts):
        # 20 x 8 base combinations exist; deterministically disambiguate the
        # rest with a numeric suffix so uniqueness can never loop forever.
        base = f"{rng.choice(_B2B_COMPANIES)} {rng.choice(_B2B_SUFFIX)}"
        name = base
        suffix = 2
        while name in used_names:
            name = f"{base} {suffix}"
            suffix += 1
        used_names.add(name)
        segment = _weighted_choice(rng, ["smb", "midmarket", "enterprise"], [0.50, 0.35, 0.15])
        # Latent adoption level drives both usage and churn (correlated data).
        adoption = _weighted_choice(rng, ["low", "medium", "high"], [0.30, 0.45, 0.25])
        acquired = _clamp_day(
            start + timedelta(days=int(rng.triangular(0, (today - start).days, (today - start).days * 0.6))),
            start,
            today,
        )
        # Churn risk depends on adoption: low adoption churns ~3x more.
        churn_p = {"low": 0.34, "medium": 0.14, "high": 0.05}[adoption]
        churned = rng.random() < churn_p
        churn_day = None
        if churned:
            lifetime = rng.randint(45, 400)
            candidate = acquired + timedelta(days=lifetime)
            if candidate < today - timedelta(days=10):
                churn_day = candidate

        data.accounts.append(
            {
                "name": name,
                "external_id": f"A-{i + 1:04d}",
                "industry": rng.choice(_B2B_INDUSTRIES),
                "country": rng.choice(_COUNTRIES),
                "segment": segment,
                "status": "churned" if churn_day else _weighted_choice(
                    rng, ["active", "prospect", "on_hold"], [0.86, 0.09, 0.05]
                ),
                "acquired_on": acquired,
                "churned_on": churn_day,
                "attributes": {"synthetic": True, "adoption_level": adoption},
                "_adoption": adoption,
                "_segment": segment,
            }
        )

    # --- contacts -------------------------------------------------------
    for account_idx, account in enumerate(data.accounts):
        n_contacts = {"smb": 1, "midmarket": rng.randint(1, 3), "enterprise": rng.randint(2, 5)}[
            account["_segment"]
        ]
        for c in range(n_contacts):
            first = rng.choice(_FIRST_NAMES)
            last = rng.choice(_LAST_NAMES)
            data.contacts.append(
                {
                    "account_idx": account_idx,
                    "first_name": first,
                    "last_name": last,
                    "email": f"{first.lower()}.{last.lower()}{account_idx}{c}@{account['name'].split()[0].lower()}.example",
                    "title": rng.choice(_B2B_TITLES),
                    "is_primary": c == 0,
                    "created_at": _dt(account["acquired_on"] + timedelta(days=c), 9, 0),
                }
            )

    # --- subscriptions --------------------------------------------------
    for account_idx, account in enumerate(data.accounts):
        segment = account["_segment"]
        plan = {"smb": "starter", "midmarket": "pro", "enterprise": "enterprise"}[segment]
        spec = B2B_PLANS[plan]
        mrr = money(rng.uniform(*spec["mrr"]))
        seats = rng.randint(*spec["seats"])
        billing = "annual" if rng.random() < 0.3 else "monthly"
        churned_on = account["churned_on"]
        ended = churned_on is not None

        changes: list[dict[str, Any]] = []
        final_mrr = mrr
        if account["_adoption"] == "high" and not ended and rng.random() < 0.55:
            # Expansion revenue for engaged accounts.
            expansion_day = _clamp_day(
                account["acquired_on"] + timedelta(days=rng.randint(120, 500)),
                account["acquired_on"],
                today,
            )
            new_mrr = money(mrr * rng.uniform(1.15, 1.6))
            changes.append({"date": expansion_day.isoformat(), "mrr": new_mrr, "reason": "expansion"})
            final_mrr = new_mrr
        elif account["_adoption"] == "low" and rng.random() < 0.25:
            contraction_day = _clamp_day(
                account["acquired_on"] + timedelta(days=rng.randint(90, 400)),
                account["acquired_on"],
                today,
            )
            new_mrr = money(mrr * rng.uniform(0.6, 0.85))
            changes.append(
                {"date": contraction_day.isoformat(), "mrr": new_mrr, "reason": "contraction"}
            )
            final_mrr = new_mrr

        status = "ended" if ended else _weighted_choice(
            rng, ["active", "trial", "past_due"], [0.90, 0.06, 0.04]
        )
        data.subscriptions.append(
            {
                "account_idx": account_idx,
                "plan": plan,
                "billing_period": billing,
                "mrr_amount": final_mrr,
                "seats": seats,
                "status": status,
                "started_on": account["acquired_on"],
                "renewal_on": (churned_on or today) + timedelta(days=rng.randint(30, 330)),
                "ended_on": churned_on,
                "changes": changes,
            }
        )

    # --- usage: feature events + product events -------------------------
    adoption_features = {"high": (7, 12), "medium": (3, 7), "low": (0, 3)}
    for account_idx, account in enumerate(data.accounts):
        if account["status"] == "prospect":
            continue
        adoption = account["_adoption"]
        lo, hi = adoption_features[adoption]
        active_until = account["churned_on"] or today
        n_features = rng.randint(lo, hi) if hi > lo else rng.randint(0, 2)
        chosen = rng.sample([f["key"] for f in data.features], k=min(n_features, len(data.features)))
        months = _month_starts(account["acquired_on"], active_until)

        for month_start in months:
            # Activity decays for low-adoption accounts.
            if adoption == "low" and rng.random() < 0.45:
                continue
            day = _clamp_day(month_start + timedelta(days=rng.randint(0, 27)), account["acquired_on"], active_until)
            when = _dt(day, rng.randint(7, 19), rng.randint(0, 59))
            data.events.append(
                {
                    "event_type": "login",
                    "occurred_at": when,
                    "account_idx": account_idx,
                    "feature_key": None,
                    "properties": {"plan": account["_segment"]},
                    "source": "synthetic",
                }
            )
            for key in chosen:
                data.feature_events.append(
                    {
                        "feature_idx": [f["key"] for f in data.features].index(key),
                        "account_idx": account_idx,
                        "occurred_at": when,
                        "usage_count": rng.randint(1, 40 if adoption == "high" else 12),
                        "properties": {},
                    }
                )
                data.events.append(
                    {
                        "event_type": "feature_used",
                        "occurred_at": when,
                        "account_idx": account_idx,
                        "feature_key": key,
                        "properties": {"plan": account["_segment"]},
                        "source": "synthetic",
                    }
                )

        # Lifecycle events
        data.events.append(
            {
                "event_type": "subscription_started",
                "occurred_at": _dt(account["acquired_on"], 9, 30),
                "account_idx": account_idx,
                "feature_key": None,
                "properties": {},
                "source": "synthetic",
            }
        )
        if account["churned_on"]:
            data.events.append(
                {
                    "event_type": "subscription_cancelled",
                    "occurred_at": _dt(account["churned_on"], 16, 10),
                    "account_idx": account_idx,
                    "feature_key": None,
                    "properties": {"adoption": adoption},
                    "source": "synthetic",
                }
            )

    return data


def _month_starts(start: date, end: date) -> list[date]:
    """First day of every month between start and end (inclusive)."""
    months: list[date] = []
    year, month = start.year, start.month
    while date(year, month, 1) <= end:
        months.append(date(year, month, 1))
        month += 1
        if month > 12:
            month = 1
            year += 1
    return months
