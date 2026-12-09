"""Seed data quality tests.

Proves the synthetic environment is usable for analytics:
- referential integrity (every FK resolves)
- workspace isolation (every row carries the right workspace_id)
- statistically real patterns (adoption vs. churn, channel vs. repeat rate)
- CSV export writes files that match the generated data
"""

from __future__ import annotations

import csv
from datetime import date
from random import Random
from typing import Any

import pytest
from fastapi.testclient import TestClient
from scripts.seed.data import generate_b2b, generate_b2c
from scripts.seed.load import (
    DEMO_PASSWORD,
    create_demo_workspace,
    ensure_demo_users,
    ensure_profiles,
    export_sample_csvs,
    seed_b2b,
    seed_b2c,
)
from sqlalchemy import text

from app.db.session import SessionLocal
from app.models import BusinessModel


@pytest.fixture()
def seeded() -> dict[str, Any]:
    """Small-but-representative seeded environment inside the test DB."""
    db = SessionLocal()
    try:
        owner, _analyst = ensure_demo_users(db)
        b2c = create_demo_workspace(
            db,
            owner,
            name="Seed Test B2C",
            business_model=BusinessModel.B2C,
            slug="seed-test-b2c",
            description="",
        )
        b2b = create_demo_workspace(
            db,
            owner,
            name="Seed Test B2B",
            business_model=BusinessModel.B2B,
            slug="seed-test-b2b",
            description="",
        )
        ensure_profiles(db, b2c, b2b)
        db.flush()

        today = date.today()
        data_b2c = generate_b2c(rng=Random(42), today=today, n_products=40, n_customers=400)
        data_b2b = generate_b2b(rng=Random(7), today=today, n_accounts=80)
        counts_b2c = seed_b2c(db, b2c, data_b2c)
        counts_b2b = seed_b2b(db, b2b, data_b2b)
        db.commit()
        return {
            "b2c": b2c,
            "b2b": b2b,
            "counts_b2c": counts_b2c,
            "counts_b2b": counts_b2b,
            "data_b2c": data_b2c,
            "data_b2b": data_b2b,
        }
    finally:
        db.close()


def test_seed_creates_expected_volumes(seeded: dict[str, Any]) -> None:
    assert seeded["counts_b2c"]["customers"] == 400
    assert seeded["counts_b2c"]["orders"] > 400  # repeat purchasers exist
    assert seeded["counts_b2c"]["events"] > 1000
    assert seeded["counts_b2b"]["accounts"] == 80
    assert seeded["counts_b2b"]["feature_events"] > 500


def test_foreign_keys_all_resolve(seeded: dict[str, Any]) -> None:
    """No orphan rows: every FK points at an existing parent."""
    with SessionLocal() as db:
        orphan_orders = db.scalar(
            text(
                "SELECT COUNT(*) FROM transactions t "
                "LEFT JOIN customers c ON c.id = t.customer_id WHERE c.id IS NULL"
            )
        )
        orphan_items = db.scalar(
            text(
                "SELECT COUNT(*) FROM transaction_items i "
                "LEFT JOIN transactions t ON t.id = i.transaction_id WHERE t.id IS NULL"
            )
        )
        orphan_subscriptions = db.scalar(
            text(
                "SELECT COUNT(*) FROM subscriptions s "
                "LEFT JOIN accounts a ON a.id = s.account_id WHERE a.id IS NULL"
            )
        )
        orphan_events = db.scalar(
            text(
                "SELECT COUNT(*) FROM events e "
                "LEFT JOIN customers c ON c.id = e.customer_id "
                "LEFT JOIN accounts a ON a.id = e.account_id "
                "WHERE e.customer_id IS NOT NULL AND c.id IS NULL "
                "   OR (e.account_id IS NOT NULL AND a.id IS NULL)"
            )
        )
    assert orphan_orders == 0
    assert orphan_items == 0
    assert orphan_subscriptions == 0
    assert orphan_events == 0


def test_every_row_is_workspace_scoped(seeded: dict[str, Any]) -> None:
    """Workspace isolation at the data level: no NULL/mismatched workspace_id."""
    with SessionLocal() as db:
        for table in (
            "customers",
            "products",
            "transactions",
            "accounts",
            "subscriptions",
            "events",
            "feature_events",
        ):
            null_ws = db.scalar(text(f"SELECT COUNT(*) FROM {table} WHERE workspace_id IS NULL"))
            assert null_ws == 0, f"{table} has rows without workspace_id"

        b2c_id = seeded["b2c"].id
        b2b_id = seeded["b2b"].id
        # B2C data never lands in the B2B workspace and vice versa.
        wrong = db.scalar(
            text("SELECT COUNT(*) FROM customers WHERE workspace_id != :ws"), {"ws": b2c_id}
        )
        assert wrong == 0
        accounts_in_b2b = db.scalar(
            text("SELECT COUNT(*) FROM accounts WHERE workspace_id = :ws"), {"ws": b2b_id}
        )
        assert accounts_in_b2b == 80


def test_b2b_adoption_churn_correlation_exists(seeded: dict[str, Any]) -> None:
    """Low-adoption accounts churn materially more than high-adoption ones.

    This is the pattern the ML/decision modules rely on - if the seed did not
    contain it, later phases would be building on fake correlations.
    """
    with SessionLocal() as db:
        rows = db.execute(
            text(
                "SELECT json_extract(attributes, '$.adoption_level') AS adoption, "
                "       SUM(CASE WHEN churned_on IS NOT NULL THEN 1 ELSE 0 END) AS churned, "
                "       COUNT(*) AS total "
                "FROM accounts GROUP BY adoption"
            )
        ).all()

    rates = {adoption: churned / total for adoption, churned, total in rows}
    assert set(rates) == {"low", "medium", "high"}
    assert rates["low"] > rates["medium"] > rates["high"]
    assert rates["low"] >= 2 * rates["high"]


def test_b2c_repeat_purchasers_exist(seeded: dict[str, Any]) -> None:
    """Orders per customer must vary (singletons and repeaters both present)."""
    with SessionLocal() as db:
        distribution = db.execute(
            text(
                "SELECT COUNT(*) FROM (SELECT customer_id, COUNT(*) AS n "
                "FROM transactions GROUP BY customer_id HAVING n > 1)"
            )
        ).scalar()
        total_customers = db.scalar(text("SELECT COUNT(*) FROM customers"))
    assert distribution is not None
    assert distribution > 0
    assert distribution < total_customers  # both groups exist


def test_csv_export_matches_generated_data(
    seeded: dict[str, Any], tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    import scripts.seed.load as load_module

    monkeypatch.setattr(load_module, "SAMPLE_DIR", tmp_path)
    written = export_sample_csvs(seeded["data_b2c"], seeded["data_b2b"])

    assert written["b2c/customers.csv"] == 400
    assert written["b2b/accounts.csv"] == 80

    orders_file = tmp_path / "b2c" / "orders.csv"
    with orders_file.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == seeded["counts_b2c"]["orders"]
    assert {"order_number", "customer_ref", "total"} <= set(rows[0])


def test_seeded_demo_accounts_can_log_in(
    client: TestClient, seeded: dict[str, Any]
) -> None:
    """Regression: seeded credentials must pass the same validation as the API.

    `email-validator` rejects reserved TLDs such as `.local`, which made the
    demo accounts unusable through `/auth/login` (422 instead of 200).
    """
    for email in ("duo@demo.example", "analyst@demo.example"):
        response = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": DEMO_PASSWORD},
        )
        assert response.status_code == 200, response.text
        assert response.json()["user"]["email"] == email

    # The seeded owner really owns both demo workspaces.
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "duo@demo.example", "password": DEMO_PASSWORD},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspaces = client.get("/api/v1/workspaces", headers=headers).json()
    assert {w["business_model"] for w in workspaces} == {"b2b", "b2c"}
