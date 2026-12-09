"""Persist synthetic datasets into the DUO database and export sample CSVs.

Single source of truth: `scripts.seed.data` generates the rows once; they are
then (a) written to the database and (b) exported as CSV under `data/sample/`
so the Data Studio has realistic files to import in Phase 2.
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.models import (  # noqa: E402
    Account,
    BusinessModel,
    BusinessProfile,
    Contact,
    Customer,
    Event,
    Feature,
    FeatureEvent,
    InventoryRecord,
    MemberRole,
    Product,
    Subscription,
    Transaction,
    TransactionItem,
    User,
    Workspace,
    WorkspaceMember,
)
from scripts.seed.data import B2BDataset, B2CDataset  # noqa: E402

SAMPLE_DIR = REPO_ROOT / "data" / "sample"
CHUNK = 500

DEMO_PASSWORD = "duo-demo-1234"


def _chunked(items: list[Any], size: int = CHUNK):
    for start in range(0, len(items), size):
        yield items[start : start + size]


def _iso(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict | list):
        return json.dumps(value, sort_keys=True)
    return value


def ensure_demo_users(db) -> tuple[User, User]:
    """Create (or fetch) the two demo accounts."""
    owner = db.scalar(select(User).where(User.email == "duo@demo.example"))
    if owner is None:
        owner = User(
            email="duo@demo.example",
            hashed_password=hash_password(DEMO_PASSWORD),
            full_name="DUO Demo Owner",
        )
        db.add(owner)
        db.flush()

    analyst = db.scalar(select(User).where(User.email == "analyst@demo.example"))
    if analyst is None:
        analyst = User(
            email="analyst@demo.example",
            hashed_password=hash_password(DEMO_PASSWORD),
            full_name="DUO Demo Analyst",
        )
        db.add(analyst)
        db.flush()
    return owner, analyst


def create_demo_workspace(
    db, owner: User, *, name: str, business_model: BusinessModel, slug: str, description: str
) -> Workspace:
    workspace = Workspace(
        name=name,
        business_model=business_model,
        slug=slug,
        description=description,
        is_demo=True,
        created_by_id=owner.id,
    )
    db.add(workspace)
    db.flush()
    db.add(WorkspaceMember(workspace_id=workspace.id, user_id=owner.id, role=MemberRole.OWNER))
    return workspace


def seed_b2c(db, workspace: Workspace, data: B2CDataset) -> dict[str, int]:
    """Load a generated e-commerce dataset into a B2C workspace."""
    ws_id = workspace.id

    products = [Product(workspace_id=ws_id, **row) for row in data.products]
    for chunk in _chunked(products):
        db.add_all(chunk)
    db.flush()

    customers = [
        Customer(
            workspace_id=ws_id,
            **{k: v for k, v in row.items() if not k.startswith("_")},
        )
        for row in data.customers
    ]
    for chunk in _chunked(customers):
        db.add_all(chunk)
    db.flush()

    orders: list[Transaction] = []
    for row in data.orders:
        payload = {
            k: v for k, v in row.items() if not k.startswith("_") and k != "customer_idx"
        }
        orders.append(
            Transaction(
                workspace_id=ws_id,
                customer_id=customers[row["customer_idx"]].id,
                **payload,
            )
        )
    for chunk in _chunked(orders):
        db.add_all(chunk)
    db.flush()

    items: list[TransactionItem] = []
    for order_row, order_obj in zip(data.orders, orders, strict=True):
        for line in order_row["_lines"]:
            items.append(
                TransactionItem(
                    transaction_id=order_obj.id,
                    product_id=products[line["product_idx"]].id,
                    quantity=line["quantity"],
                    unit_price=line["unit_price"],
                    unit_cost=line["unit_cost"],
                    line_total=line["line_total"],
                )
            )
    for chunk in _chunked(items):
        db.add_all(chunk)

    inventory = [
        InventoryRecord(
            workspace_id=ws_id,
            product_id=products[row["product_idx"]].id,
            quantity_on_hand=row["quantity_on_hand"],
            reorder_point=row["reorder_point"],
            updated_at=row["updated_at"],
            notes=row["notes"],
        )
        for row in data.inventory
    ]
    for chunk in _chunked(inventory):
        db.add_all(chunk)

    events = [
        Event(
            workspace_id=ws_id,
            customer_id=customers[row["customer_idx"]].id,
            **{k: v for k, v in row.items() if k != "customer_idx"},
        )
        for row in data.events
    ]
    for chunk in _chunked(events):
        db.add_all(chunk)
    db.flush()

    return {
        "products": len(products),
        "customers": len(customers),
        "orders": len(orders),
        "order_items": len(items),
        "inventory_records": len(inventory),
        "events": len(events),
    }


def seed_b2b(db, workspace: Workspace, data: B2BDataset) -> dict[str, int]:
    """Load a generated SaaS dataset into a B2B workspace."""
    ws_id = workspace.id

    accounts = [
        Account(
            workspace_id=ws_id,
            **{k: v for k, v in row.items() if not k.startswith("_")},
        )
        for row in data.accounts
    ]
    for chunk in _chunked(accounts):
        db.add_all(chunk)
    db.flush()

    contacts = [
        Contact(
            account_id=accounts[row["account_idx"]].id,
            **{k: v for k, v in row.items() if k != "account_idx"},
        )
        for row in data.contacts
    ]
    for chunk in _chunked(contacts):
        db.add_all(chunk)

    subscriptions = [
        Subscription(
            workspace_id=ws_id,
            account_id=accounts[row["account_idx"]].id,
            **{k: v for k, v in row.items() if k != "account_idx"},
        )
        for row in data.subscriptions
    ]
    for chunk in _chunked(subscriptions):
        db.add_all(chunk)

    features = [Feature(workspace_id=ws_id, **row) for row in data.features]
    db.add_all(features)
    db.flush()

    feature_events = [
        FeatureEvent(
            workspace_id=ws_id,
            feature_id=features[row["feature_idx"]].id,
            account_id=accounts[row["account_idx"]].id,
            **{k: v for k, v in row.items() if k not in ("feature_idx", "account_idx")},
        )
        for row in data.feature_events
    ]
    for chunk in _chunked(feature_events):
        db.add_all(chunk)

    events = [
        Event(
            workspace_id=ws_id,
            account_id=accounts[row["account_idx"]].id,
            **{k: v for k, v in row.items() if k != "account_idx"},
        )
        for row in data.events
    ]
    for chunk in _chunked(events):
        db.add_all(chunk)
    db.flush()

    return {
        "accounts": len(accounts),
        "contacts": len(contacts),
        "subscriptions": len(subscriptions),
        "features": len(features),
        "feature_events": len(feature_events),
        "events": len(events),
    }


def ensure_profiles(db, b2c: Workspace, b2b: Workspace) -> None:
    """Create business profiles with model-specific defaults."""
    if db.scalar(select(BusinessProfile).where(BusinessProfile.workspace_id == b2c.id)) is None:
        db.add(
            BusinessProfile(
                workspace_id=b2c.id,
                legal_name="Northwind Goods LLC",
                industry="E-commerce / Retail",
                website="https://northwind-goods.example",
                currency="USD",
                timezone="America/New_York",
                country="US",
                founded_year=2019,
                config={
                    "target_repeat_rate": 0.35,
                    "target_aov_growth": 0.05,
                    "primary_channel": "paid_social",
                    "synthetic": True,
                },
            )
        )
    if db.scalar(select(BusinessProfile).where(BusinessProfile.workspace_id == b2b.id)) is None:
        db.add(
            BusinessProfile(
                workspace_id=b2b.id,
                legal_name="Helios Analytics GmbH",
                industry="SaaS / Analytics",
                website="https://helios-analytics.example",
                currency="EUR",
                timezone="Europe/Berlin",
                country="DE",
                founded_year=2017,
                config={
                    "sales_cycle_days": 42,
                    "target_nrr": 112,
                    "target_gross_retention": 91,
                    "synthetic": True,
                },
            )
        )


# --------------------------------------------------------------------- CSV


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def export_sample_csvs(data_b2c: B2CDataset, data_b2b: B2BDataset) -> dict[str, int]:
    """Write CSV copies of both synthetic datasets under data/sample/."""
    b2c_dir = SAMPLE_DIR / "b2c"
    b2b_dir = SAMPLE_DIR / "b2b"
    written: dict[str, int] = {}

    product_rows = [
        {k: _iso(v) for k, v in row.items()} for row in data_b2c.products
    ]
    _write_csv(b2c_dir / "products.csv", product_rows)
    written["b2c/products.csv"] = len(product_rows)

    customer_rows = [
        {k: _iso(v) for k, v in row.items() if not k.startswith("_")}
        for row in data_b2c.customers
    ]
    _write_csv(b2c_dir / "customers.csv", customer_rows)
    written["b2c/customers.csv"] = len(customer_rows)

    customer_emails = [row["external_id"] for row in data_b2c.customers]
    order_rows = []
    item_rows = []
    for row in data_b2c.orders:
        order_rows.append(
            {
                "order_number": row["order_number"],
                "customer_ref": customer_emails[row["customer_idx"]],
                "ordered_at": _iso(row["ordered_at"]),
                "status": row["status"],
                "channel": row["channel"],
                "currency": row["currency"],
                "subtotal": row["subtotal"],
                "discount": row["discount"],
                "tax": row["tax"],
                "total": row["total"],
                "cost_total": row["cost_total"],
            }
        )
        for line in row["_lines"]:
            item_rows.append(
                {
                    "order_number": row["order_number"],
                    "sku": data_b2c.products[line["product_idx"]]["sku"],
                    "quantity": line["quantity"],
                    "unit_price": line["unit_price"],
                    "unit_cost": line["unit_cost"],
                    "line_total": line["line_total"],
                }
            )
    _write_csv(b2c_dir / "orders.csv", order_rows)
    _write_csv(b2c_dir / "order_items.csv", item_rows)
    written["b2c/orders.csv"] = len(order_rows)
    written["b2c/order_items.csv"] = len(item_rows)

    _write_csv(
        b2c_dir / "events.csv",
        [
            {
                "event_type": row["event_type"],
                "occurred_at": _iso(row["occurred_at"]),
                "customer_ref": customer_emails[row["customer_idx"]],
                "session_id": row["session_id"],
                "feature_key": row["feature_key"] or "",
                "properties": _iso(row["properties"]),
            }
            for row in data_b2c.events
        ],
    )
    written["b2c/events.csv"] = len(data_b2c.events)

    account_refs = [row["external_id"] for row in data_b2b.accounts]
    _write_csv(
        b2b_dir / "accounts.csv",
        [{k: _iso(v) for k, v in row.items() if not k.startswith("_")} for row in data_b2b.accounts],
    )
    written["b2b/accounts.csv"] = len(data_b2b.accounts)

    _write_csv(
        b2b_dir / "contacts.csv",
        [
            {
                "account_ref": account_refs[row["account_idx"]],
                "first_name": row["first_name"],
                "last_name": row["last_name"],
                "email": row["email"],
                "title": row["title"],
                "is_primary": row["is_primary"],
            }
            for row in data_b2b.contacts
        ],
    )
    written["b2b/contacts.csv"] = len(data_b2b.contacts)

    _write_csv(
        b2b_dir / "subscriptions.csv",
        [
            {
                "account_ref": account_refs[row["account_idx"]],
                "plan": row["plan"],
                "billing_period": row["billing_period"],
                "mrr_amount": row["mrr_amount"],
                "seats": row["seats"],
                "status": row["status"],
                "started_on": _iso(row["started_on"]),
                "renewal_on": _iso(row["renewal_on"]),
                "ended_on": _iso(row["ended_on"]),
            }
            for row in data_b2b.subscriptions
        ],
    )
    written["b2b/subscriptions.csv"] = len(data_b2b.subscriptions)

    _write_csv(
        b2b_dir / "feature_usage.csv",
        [
            {
                "feature_key": data_b2b.features[row["feature_idx"]]["key"],
                "account_ref": account_refs[row["account_idx"]],
                "occurred_at": _iso(row["occurred_at"]),
                "usage_count": row["usage_count"],
            }
            for row in data_b2b.feature_events
        ],
    )
    written["b2b/feature_usage.csv"] = len(data_b2b.feature_events)

    _write_csv(
        b2b_dir / "events.csv",
        [
            {
                "event_type": row["event_type"],
                "occurred_at": _iso(row["occurred_at"]),
                "account_ref": account_refs[row["account_idx"]],
                "feature_key": row["feature_key"] or "",
                "properties": _iso(row["properties"]),
            }
            for row in data_b2b.events
        ],
    )
    written["b2b/events.csv"] = len(data_b2b.events)

    return written
