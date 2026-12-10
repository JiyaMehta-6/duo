"""Customer Intelligence API: RFM, cohorts, customer value, account health.

Every expectation is hand-derived from the seeded rows (or from the local
seeds below), so scoring, cohort arithmetic and health labelling are pinned
to exact values.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from fastapi.testclient import TestClient

from app.db.session import SessionLocal
from app.models.commerce import Customer, Transaction
from app.models.enums import AccountStatus, SubscriptionStatus, TransactionStatus
from tests.conftest import create_workspace, register
from tests.test_analytics_api import SPAN, seed_b2b, seed_b2c

D = Decimal


def get(client: TestClient, headers: dict[str, str], url: str):
    response = client.get(url, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


# --------------------------------------------------------------------------- #
# RFM
# --------------------------------------------------------------------------- #


def test_rfm_scores_buyers_on_min_max_normalisation(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_b2c(ws)

    data = get(client, headers, f"/api/v1/workspaces/{ws}/rfm?{SPAN}")
    assert data["total_buyers"] == 2
    alice, bob = data["customers"]  # best score first

    # alice: 2 paid orders (110 + 60), last on Jan 7 → recency 0 days
    assert alice["label"] == "alice@example.com"
    assert alice["recency_days"] == 0
    assert alice["frequency"] == 2
    assert alice["monetary"] == 170.0
    assert (alice["r"], alice["f"], alice["m"]) == (5, 5, 5)
    assert alice["segment"] == "champions"

    # bob: 1 paid order (80), last on Jan 6 → recency 1 day; worst on
    # every dimension → floor of each scale
    assert bob["label"] == "bob@example.com"
    assert bob["recency_days"] == 1
    assert bob["frequency"] == 1
    assert bob["monetary"] == 80.0
    assert (bob["r"], bob["f"], bob["m"]) == (1, 1, 1)
    assert bob["segment"] == "hibernating"

    segments = {s["key"]: s for s in data["segments"]}
    assert set(segments) == {"champions", "hibernating"}
    assert segments["champions"]["share"] == 0.5
    assert segments["hibernating"]["share"] == 0.5


def test_rfm_is_empty_not_wrong_on_a_workspace_without_orders(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    data = get(client, headers, f"/api/v1/workspaces/{ws}/rfm?{SPAN}")
    assert data["total_buyers"] == 0
    assert data["customers"] == []
    assert data["segments"] == []


def test_rfm_scores_a_flat_distribution_at_the_midpoint(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    db = SessionLocal()
    try:
        lone = Customer(
            workspace_id=ws, email="lone@example.com", acquisition_date=date(2026, 1, 2)
        )
        db.add(lone)
        db.flush()
        db.add(
            Transaction(
                workspace_id=ws,
                order_number="SO-9",
                customer_id=lone.id,
                ordered_at=datetime(2026, 1, 3, 9, 0),
                status=TransactionStatus.PAID,
                total=D("40.00"),
                tax=D("0.00"),
            )
        )
        db.commit()
    finally:
        db.close()

    data = get(client, headers, f"/api/v1/workspaces/{ws}/rfm?{SPAN}")
    (buyer,) = data["customers"]
    # One buyer: min == max on every dimension → midpoint, not a fake 5.
    assert (buyer["r"], buyer["f"], buyer["m"]) == (3, 3, 3)
    assert buyer["segment"] == "new"  # recent but not frequent/spendy


# --------------------------------------------------------------------------- #
# Cohorts
# --------------------------------------------------------------------------- #


def test_cohorts_reconcile_with_seed_b2c(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_b2c(ws)

    data = get(client, headers, f"/api/v1/workspaces/{ws}/cohorts?{SPAN}")
    (row,) = data["cohorts"]
    assert row["cohort"] == "2026-01"  # both first orders fall in January
    assert row["size"] == 2
    assert row["periods"] == [{"offset": 0, "active": 2, "retention": 1.0}]


def test_cohort_retention_decays_across_months(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]

    db = SessionLocal()
    try:
        def buyer(email: str) -> Customer:
            row = Customer(workspace_id=ws, email=email, acquisition_date=date(2025, 12, 1))
            db.add(row)
            db.flush()
            return row

        def order(cust: Customer, day: datetime, total: str) -> None:
            db.add(
                Transaction(
                    workspace_id=ws,
                    order_number=f"SO-{cust.id}-{day.day}",
                    customer_id=cust.id,
                    ordered_at=day,
                    status=TransactionStatus.PAID,
                    total=D(total),
                    tax=D("0.00"),
                )
            )

        carol = buyer("carol@example.com")
        dave = buyer("dave@example.com")
        eve = buyer("eve@example.com")
        order(carol, datetime(2025, 12, 15, 10, 0), "100.00")
        order(carol, datetime(2026, 1, 10, 10, 0), "50.00")
        order(dave, datetime(2025, 12, 20, 10, 0), "70.00")
        order(eve, datetime(2026, 1, 5, 10, 0), "30.00")
        db.commit()
    finally:
        db.close()

    query = "from=2025-12-01&to=2026-01-31"
    data = get(client, headers, f"/api/v1/workspaces/{ws}/cohorts?{query}")

    december, january = data["cohorts"]
    # December cohort: carol + dave; both buy in Dec, only carol in Jan.
    assert december["cohort"] == "2025-12"
    assert december["size"] == 2
    assert december["periods"] == [
        {"offset": 0, "active": 2, "retention": 1.0},
        {"offset": 1, "active": 1, "retention": 0.5},
    ]
    # January cohort: eve only, active in her first month.
    assert january["cohort"] == "2026-01"
    assert january["size"] == 1
    assert january["periods"] == [{"offset": 0, "active": 1, "retention": 1.0}]


# --------------------------------------------------------------------------- #
# Customer value
# --------------------------------------------------------------------------- #


def test_customer_value_is_hand_computable(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_b2c(ws)

    data = get(client, headers, f"/api/v1/workspaces/{ws}/customer-value?{SPAN}")
    assert data["paying_customers"] == 2
    assert data["orders"] == 3
    assert data["revenue"] == 250.0  # 110 + 80 + 60
    assert data["revenue_per_customer"] == 125.0
    assert data["avg_orders_per_customer"] == 1.5  # 3 orders / 2 buyers
    assert data["repeat_rate"] == 0.5  # alice bought twice
    assert data["avg_lifespan_days"] == 1.0  # alice 2 days, bob 0 → mean 1
    assert data["new_customers"] == 2  # both first-ever orders inside the range
    # Honest gap: no spend data → no CAC, never a made-up number.
    assert data["cac"] is None
    assert "marketing spend" in data["note"]


def test_customer_value_on_an_empty_workspace_is_null_not_zero(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    data = get(client, headers, f"/api/v1/workspaces/{ws}/customer-value?{SPAN}")
    assert data["paying_customers"] == 0
    assert data["revenue"] == 0
    assert data["revenue_per_customer"] is None
    assert data["repeat_rate"] is None
    assert data["avg_lifespan_days"] is None
    assert data["cac"] is None


# --------------------------------------------------------------------------- #
# B2B account health
# --------------------------------------------------------------------------- #


def test_account_health_labels_from_stored_rows(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers, name="SaaS", model="b2b")["id"]
    seed_b2b(ws)

    data = get(client, headers, f"/api/v1/workspaces/{ws}/account-health?{SPAN}")
    acme, globex = data["accounts"]  # sorted by MRR: 500 then 0

    assert data["total_mrr"] == 500.0
    assert acme["name"] == "Acme GmbH"
    assert acme["health"] == "active"
    assert acme["mrr"] == 500.0
    assert acme["seats"] == 3
    assert acme["tenure_days"] == 5  # acquired Jan 2 → Jan 7
    assert acme["renewal_on"] is None
    assert acme["flags"] == []

    assert globex["name"] == "Globex Inc"
    assert globex["health"] == "churned"  # churned_on Jan 6 ≤ range end
    assert globex["mrr"] == 0.0  # ended subscription is not live MRR
    assert globex["tenure_days"] == 4


def test_account_health_flags_renewals_and_trials(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers, name="SaaS2", model="b2b")["id"]

    db = SessionLocal()
    try:
        from app.models.b2b import Account, Subscription

        renewer = Account(
            workspace_id=ws,
            name="Renewer Co",
            segment="mid",
            status=AccountStatus.ACTIVE,
            acquired_on=date(2025, 6, 1),
        )
        trialing = Account(
            workspace_id=ws,
            name="Trial Co",
            segment="smb",
            status=AccountStatus.ACTIVE,
            acquired_on=date(2026, 1, 2),
        )
        db.add_all([renewer, trialing])
        db.flush()
        db.add_all(
            [
                Subscription(
                    workspace_id=ws,
                    account_id=renewer.id,
                    plan="standard",
                    mrr_amount=D("200.00"),
                    seats=2,
                    status=SubscriptionStatus.ACTIVE,
                    started_on=date(2025, 6, 1),
                    renewal_on=date(2026, 1, 10),  # 3 days after the range end
                ),
                Subscription(
                    workspace_id=ws,
                    account_id=trialing.id,
                    plan="trial",
                    mrr_amount=D("0.00"),
                    seats=1,
                    status=SubscriptionStatus.TRIAL,
                    started_on=date(2026, 1, 2),
                ),
            ]
        )
        db.commit()
    finally:
        db.close()

    data = get(client, headers, f"/api/v1/workspaces/{ws}/account-health?{SPAN}")
    by_name = {a["name"]: a for a in data["accounts"]}
    assert by_name["Renewer Co"]["health"] == "renewal_due"
    assert by_name["Renewer Co"]["renewal_on"] == "2026-01-10"
    assert by_name["Renewer Co"]["flags"] == ["renewal_due"]
    assert by_name["Renewer Co"]["mrr"] == 200.0
    assert by_name["Trial Co"]["health"] == "trial"
    assert by_name["Trial Co"]["mrr"] == 0.0


# --------------------------------------------------------------------------- #
# Model awareness and authorisation
# --------------------------------------------------------------------------- #


def test_endpoints_are_model_aware(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    b2c = create_workspace(client, headers, name="Retail", model="b2c")["id"]
    b2b = create_workspace(client, headers, name="SaaS", model="b2b")["id"]

    for path in ("rfm", "cohorts", "customer-value"):
        assert (
            client.get(f"/api/v1/workspaces/{b2b}/{path}?{SPAN}", headers=headers).status_code
            == 404
        )
    assert (
        client.get(f"/api/v1/workspaces/{b2c}/account-health?{SPAN}", headers=headers).status_code
        == 404
    )


def test_endpoints_respect_authorisation(client: TestClient) -> None:
    owner = register(client, "owner@example.com")
    ws = create_workspace(client, owner)["id"]
    viewer = register(client, "viewer@example.com")
    assert (
        client.post(
            f"/api/v1/workspaces/{ws}/members",
            json={"email": "viewer@example.com", "role": "viewer"},
            headers=owner,
        ).status_code
        in (200, 201)
    )
    outsider = register(client, "outsider@example.com")

    assert client.get(f"/api/v1/workspaces/{ws}/rfm?{SPAN}", headers=viewer).status_code == 200
    assert client.get(f"/api/v1/workspaces/{ws}/rfm?{SPAN}", headers=outsider).status_code == 404
    assert client.get(f"/api/v1/workspaces/{ws}/rfm?{SPAN}").status_code == 401
