"""Analytics API: catalog, series and scorecards computed from real rows.

Every expectation below is derived by hand from the seeded rows (money,
counts, rates), so a regression in bucketing, filtering, joins, rounding or
authorisation fails here with an exact number to compare against.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient

from app.db.session import SessionLocal
from app.models.b2b import Account, Subscription
from app.models.commerce import Customer, Product, Transaction, TransactionItem
from app.models.enums import (
    AccountStatus,
    SubscriptionStatus,
    TransactionStatus,
)
from tests.conftest import create_workspace, register

# A fixed, fully known week: 2026-01-01 (Thursday) … 2026-01-07 (Wednesday).
START, END = "2026-01-01", "2026-01-07"
SPAN = f"from={START}&to={END}"

D = Decimal


# --------------------------------------------------------------------------- #
# Seeding helpers — one B2C week and one B2B week with hand-checkable numbers
# --------------------------------------------------------------------------- #


def seed_b2c(workspace_id: int) -> None:
    """Three paid orders (250 net revenue), one refund, two customers.

    revenue = Σ(total − tax) of paid orders = 110 + 80 + 60 = 250
    orders  = 3 · refunds = 50 · gross margin = 250 − (40+20+10) = 180
    """
    db = SessionLocal()
    try:
        alice = Customer(
            workspace_id=workspace_id,
            email="alice@example.com",
            country="PT",
            acquisition_channel="email",
            acquisition_date=date(2026, 1, 5),
        )
        bob = Customer(
            workspace_id=workspace_id,
            email="bob@example.com",
            country="ES",
            acquisition_channel="social",
            acquisition_date=date(2026, 1, 6),
        )
        db.add_all([alice, bob])
        db.flush()

        product = Product(
            workspace_id=workspace_id, sku="SKU-1", name="Widget", price=D("10.00")
        )
        db.add(product)
        db.flush()

        orders = [
            # order_number, customer, day, channel, total, tax, cost
            ("SO-1", alice, 5, "email", "120.00", "10.00", "40.00"),
            ("SO-2", bob, 6, "social", "80.00", "0.00", "20.00"),
            ("SO-4", alice, 7, "email", "60.00", "0.00", "10.00"),
        ]
        first: Transaction | None = None
        for number, customer, day, channel, total, tax, cost in orders:
            txn = Transaction(
                workspace_id=workspace_id,
                order_number=number,
                customer_id=customer.id,
                ordered_at=datetime(2026, 1, day, 12, 0),
                status=TransactionStatus.PAID,
                channel=channel,
                subtotal=D(total),
                tax=D(tax),
                total=D(total),
                cost_total=D(cost),
            )
            db.add(txn)
            if first is None:
                first = txn
        db.flush()

        # Refunded order: counts towards refunds, never towards revenue.
        db.add(
            Transaction(
                workspace_id=workspace_id,
                order_number="SO-3",
                customer_id=bob.id,
                ordered_at=datetime(2026, 1, 6, 15, 0),
                status=TransactionStatus.REFUNDED,
                channel="social",
                subtotal=D("50.00"),
                total=D("50.00"),
            )
        )
        # Two units on the first order → units_sold = 2.
        assert first is not None
        db.add(
            TransactionItem(
                transaction_id=first.id,
                product_id=product.id,
                quantity=2,
                unit_price=D("10.00"),
                unit_cost=D("5.00"),
                line_total=D("20.00"),
            )
        )
        db.commit()
    finally:
        db.close()


def seed_b2b(workspace_id: int) -> None:
    """Two accounts (one churned mid-week) and two subscriptions.

    MRR (live subscriptions only) = 500; ARR = 6 000;
    churned = 1 of the 2 accounts at risk → churn_rate = 0.5.
    """
    db = SessionLocal()
    try:
        acme = Account(
            workspace_id=workspace_id,
            name="Acme GmbH",
            country="DE",
            segment="mid",
            status=AccountStatus.ACTIVE,
            acquired_on=date(2026, 1, 2),
        )
        globex = Account(
            workspace_id=workspace_id,
            name="Globex Inc",
            country="US",
            segment="smb",
            status=AccountStatus.CHURNED,
            acquired_on=date(2026, 1, 3),
            churned_on=date(2026, 1, 6),
        )
        db.add_all([acme, globex])
        db.flush()

        db.add_all(
            [
                Subscription(
                    workspace_id=workspace_id,
                    account_id=acme.id,
                    plan="standard",
                    mrr_amount=D("500.00"),
                    seats=3,
                    status=SubscriptionStatus.ACTIVE,
                    started_on=date(2026, 1, 2),
                ),
                # Ended: excluded from MRR entirely (status is not live).
                Subscription(
                    workspace_id=workspace_id,
                    account_id=globex.id,
                    plan="starter",
                    mrr_amount=D("300.00"),
                    seats=1,
                    status=SubscriptionStatus.ENDED,
                    started_on=date(2026, 1, 3),
                    ended_on=date(2026, 1, 6),
                ),
            ]
        )
        db.commit()
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# Request helpers
# --------------------------------------------------------------------------- #


def catalog(client: TestClient, headers: dict[str, str], ws: int) -> dict[str, Any]:
    response = client.get(f"/api/v1/workspaces/{ws}/metrics", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def series(
    client: TestClient,
    headers: dict[str, str],
    ws: int,
    key: str,
    query: str = SPAN,
) -> dict[str, Any]:
    response = client.get(
        f"/api/v1/workspaces/{ws}/metrics/{key}/series?{query}", headers=headers
    )
    assert response.status_code == 200, response.text
    return response.json()


def scorecard(
    client: TestClient, headers: dict[str, str], ws: int, query: str = SPAN
) -> dict[str, Any]:
    response = client.get(f"/api/v1/workspaces/{ws}/scorecard?{query}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def status(client: TestClient, url: str, headers: dict[str, str] | None = None) -> int:
    return client.get(url, headers=headers or {}).status_code


# --------------------------------------------------------------------------- #
# Catalog
# --------------------------------------------------------------------------- #


def test_catalog_lists_b2c_metrics_with_metadata(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    data = catalog(client, headers, ws)

    assert data["business_model"] == "b2c"
    assert data["dimensions"] == ["channel", "country", "acquisition", "category"]
    keys = {metric["key"] for metric in data["metrics"]}
    assert {"revenue", "orders", "aov", "refunds", "customers_total"} <= keys
    revenue = next(m for m in data["metrics"] if m["key"] == "revenue")
    assert revenue["unit"] == "currency"
    assert revenue["kind"] == "flow"
    assert "total" in revenue["formula"].lower() or "Σ" in revenue["formula"] or revenue["formula"]


def test_catalog_never_leaks_the_other_model_s_metrics(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    b2c = create_workspace(client, headers, name="Retail", model="b2c")["id"]
    b2b = create_workspace(client, headers, name="SaaS", model="b2b")["id"]

    b2c_keys = {m["key"] for m in catalog(client, headers, b2c)["metrics"]}
    b2b_keys = {m["key"] for m in catalog(client, headers, b2b)["metrics"]}
    assert "mrr" not in b2c_keys and "revenue" in b2c_keys
    assert "revenue" not in b2b_keys and "mrr" in b2b_keys
    assert catalog(client, headers, b2b)["dimensions"] == ["country", "segment", "plan"]


# --------------------------------------------------------------------------- #
# Series: hand-computed B2C numbers
# --------------------------------------------------------------------------- #


def test_revenue_series_is_zero_filled_and_totaled(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_b2c(ws)

    data = series(client, headers, ws, "revenue")
    values = {p["period"]: p["value"] for p in data["points"]}

    assert data["granularity"] == "day"
    assert len(data["points"]) == 7  # Jan 1 … Jan 7, empty days explicit zeros
    assert values["2026-01-01"] == 0
    assert values["2026-01-05"] == 110  # 120 total − 10 tax
    assert values["2026-01-06"] == 80  # refunded order excluded
    assert values["2026-01-07"] == 60
    assert data["total"] == 250
    assert data["range"] == {"from": START, "to": END}
    assert data["stats"]["count"] == 7
    assert data["stats"]["max"] == 110
    assert data["stats"]["mean"] == round(250 / 7, 2)


def test_orders_aov_and_derived_metrics(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_b2c(ws)

    assert series(client, headers, ws, "orders")["total"] == 3
    aov = series(client, headers, ws, "aov")
    assert aov["total"] == 83.33  # 250 / 3, currency rounded to cents
    assert aov["metric"]["kind"] == "derived"

    margin = series(client, headers, ws, "gross_margin")
    assert margin["total"] == 180  # 250 − (40 + 20 + 10)
    rate = series(client, headers, ws, "margin_rate")
    assert rate["total"] == 0.72  # 180 / 250, ratio rounded to 4 dp


def test_refunds_and_refund_rate(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_b2c(ws)

    refunds = series(client, headers, ws, "refunds")
    assert refunds["total"] == 50
    assert {p["period"]: p["value"] for p in refunds["points"]}["2026-01-06"] == 50

    rate = series(client, headers, ws, "refund_rate")
    # 50 refunded ÷ (250 settled + 50 refunded) = 0.1667
    assert rate["total"] == 0.1667


def test_units_sold_counts_line_quantities_once(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_b2c(ws)

    # One order line with quantity 2; the join must not double-count revenue
    # rows, and the summed value lives on the line.
    assert series(client, headers, ws, "units_sold")["total"] == 2


def test_customer_metrics_distinct_and_total(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_b2c(ws)

    # Alice ordered twice: distinct counting must report customers, not orders.
    assert series(client, headers, ws, "active_customers")["total"] == 2
    assert series(client, headers, ws, "new_customers")["total"] == 2
    assert series(client, headers, ws, "customers_total")["total"] == 2

    acquired = {p["period"]: p["value"] for p in series(
        client, headers, ws, "new_customers"
    )["points"]}
    assert acquired["2026-01-05"] == 1
    assert acquired["2026-01-06"] == 1
    assert acquired["2026-01-07"] == 0


def test_week_granularity_folds_days_without_losing_totals(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_b2c(ws)

    weekly = series(client, headers, ws, "revenue", f"{SPAN}&granularity=week")
    assert weekly["granularity"] == "week"
    assert weekly["total"] == 250
    labels = [p["period"] for p in weekly["points"]]
    assert labels == ["2026-W01", "2026-W02"]  # Mon-start weeks, partial edges
    values = {p["period"]: p["value"] for p in weekly["points"]}
    assert values["2026-W01"] == 0  # Jan 1–4: no orders
    assert values["2026-W02"] == 250  # Jan 5–7: all three orders

    monthly = series(client, headers, ws, "revenue", f"{SPAN}&granularity=month")
    assert [p["period"] for p in monthly["points"]] == ["2026-01"]
    assert monthly["total"] == 250


def test_breakdown_by_channel_ranks_largest_first(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_b2c(ws)

    data = series(client, headers, ws, "revenue", f"{SPAN}&breakdown=channel")
    assert data["breakdown"] == [
        {"key": "email", "value": 170},  # SO-1 (110) + SO-4 (60)
        {"key": "social", "value": 80},  # refunded order excluded
    ]

    by_country = series(client, headers, ws, "revenue", f"{SPAN}&breakdown=country")
    assert {item["key"] for item in by_country["breakdown"]} == {"PT", "ES"}


def test_breakdown_by_category_is_line_level_and_exact(client: TestClient) -> None:
    """ADR-020: `category` splits a value that lives on the order line.

    Two paid orders, one line each, different product categories — the split
    must add up to the undivided total, and order-level metrics must refuse
    the dimension instead of double counting.
    """
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]

    db = SessionLocal()
    try:
        customer = Customer(
            workspace_id=ws, email="cat@example.com", acquisition_channel="email"
        )
        db.add(customer)
        db.flush()
        lines = [
            # order, sku, category, quantity
            ("SO-1", "SKU-A", "Apparel", 3),
            ("SO-2", "SKU-H", "Home", 5),
        ]
        for number, sku, category, quantity in lines:
            product = Product(
                workspace_id=ws, sku=sku, name=sku, category=category, price=D("10.00")
            )
            db.add(product)
            db.flush()
            txn = Transaction(
                workspace_id=ws,
                order_number=number,
                customer_id=customer.id,
                ordered_at=datetime(2026, 1, 5, 12, 0),
                status=TransactionStatus.PAID,
                channel="email",
                subtotal=D("10.00"),
                total=D("10.00"),
                cost_total=D("4.00"),
            )
            db.add(txn)
            db.flush()
            db.add(
                TransactionItem(
                    transaction_id=txn.id,
                    product_id=product.id,
                    quantity=quantity,
                    unit_price=D("10.00"),
                    unit_cost=D("4.00"),
                    line_total=D("10.00"),
                )
            )
        db.commit()
    finally:
        db.close()

    units = series(client, headers, ws, "units_sold", f"{SPAN}&breakdown=category")
    assert units["breakdown"] == [
        {"key": "Home", "value": 5},
        {"key": "Apparel", "value": 3},
    ]
    assert units["total"] == 8  # the split reconciles with the whole

    # Order-level money counts orders, not lines: a category split would
    # double count a two-category order, so it is refused with the reasons.
    refused = client.get(
        f"/api/v1/workspaces/{ws}/metrics/revenue/series?{SPAN}&breakdown=category",
        headers=headers,
    )
    assert refused.status_code == 422
    assert "channel, country" in refused.json()["detail"]


def test_comparison_uses_the_equal_length_previous_period(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_b2c(ws)

    data = series(client, headers, ws, "revenue")
    comparison = data["comparison"]
    assert comparison["previous_total"] == 0  # Dec 25–31 has no orders
    assert comparison["change"] == 250
    assert comparison["change_pct"] is None  # growth from zero is undefined

    without = series(client, headers, ws, "revenue", f"{SPAN}&compare=false")
    assert without["comparison"] is None


def test_moving_average_ramps_over_the_window(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_b2c(ws)

    data = series(client, headers, ws, "revenue", f"{SPAN}&moving_average=3")
    window = [p["value"] for p in data["moving_average"]]
    assert len(window) == 7
    assert window[0] is None and window[1] is None  # ramp: no backfill
    assert window[4] == 36.67  # mean(0, 0, 110) over Jan 3–5
    assert window[6] == round((110 + 80 + 60) / 3, 2)


# --------------------------------------------------------------------------- #
# Scorecards
# --------------------------------------------------------------------------- #


def test_default_scorecard_returns_the_model_s_kpi_strip(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_b2c(ws)

    data = scorecard(client, headers, ws)
    items = {item["key"]: item for item in data["items"]}
    assert list(items) == ["revenue", "orders", "aov", "active_customers"]
    assert items["revenue"]["value"] == 250
    assert items["revenue"]["previous"] == 0
    assert items["revenue"]["change"] == 250
    assert items["orders"]["value"] == 3
    assert items["aov"]["value"] == 83.33
    assert items["active_customers"]["value"] == 2
    assert data["range"] == {"from": START, "to": END}


def test_scorecard_accepts_explicit_keys_and_deduplicates(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_b2c(ws)

    data = scorecard(client, headers, ws, f"{SPAN}&keys=orders, revenue,orders")
    assert [item["key"] for item in data["items"]] == ["orders", "revenue"]
    assert data["items"][0]["value"] == 3


# --------------------------------------------------------------------------- #
# B2B: MRR, ARR, churn
# --------------------------------------------------------------------------- #


def test_b2b_mrr_arr_and_churn_rate(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers, name="SaaS", model="b2b")["id"]
    seed_b2b(ws)

    mrr = series(client, headers, ws, "mrr")
    values = {p["period"]: p["value"] for p in mrr["points"]}
    assert values["2026-01-01"] == 0  # subscription starts Jan 2
    assert values["2026-01-02"] == 500  # ended subscription never counted
    assert values["2026-01-07"] == 500
    assert mrr["total"] == 500

    arr = series(client, headers, ws, "arr")
    assert arr["total"] == 6000  # MRR × 12

    assert series(client, headers, ws, "active_subscriptions")["total"] == 1
    assert series(client, headers, ws, "seats")["total"] == 3
    assert series(client, headers, ws, "new_accounts")["total"] == 2
    assert series(client, headers, ws, "churned_accounts")["total"] == 1

    churn = series(client, headers, ws, "churn_rate")
    churn_values = {p["period"]: p["value"] for p in churn["points"]}
    assert churn_values["2026-01-06"] == 0.5  # 1 churned ÷ 2 at risk
    assert churn_values["2026-01-07"] == 0  # only Acme still live
    assert churn_values["2026-01-01"] is None  # nobody at risk yet → undefined
    assert churn["total"] == 0.5  # 1 churned ÷ 2 at risk during the week

    by_segment = series(client, headers, ws, "mrr", f"{SPAN}&breakdown=segment")
    assert by_segment["breakdown"] == [{"key": "mid", "value": 500}]

    score = scorecard(client, headers, ws)
    assert [item["key"] for item in score["items"]] == [
        "mrr",
        "arr",
        "new_accounts",
        "churn_rate",
    ]


# --------------------------------------------------------------------------- #
# Empty workspace: honest zeros, not nulls or errors
# --------------------------------------------------------------------------- #


def test_empty_workspace_returns_all_zero_series(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]

    data = series(client, headers, ws, "revenue")
    assert data["total"] == 0
    assert all(p["value"] == 0 for p in data["points"])
    assert data["stats"]["max"] == 0
    assert data["breakdown"] is None

    empty_score = scorecard(client, headers, ws)
    values = {item["key"]: item["value"] for item in empty_score["items"]}
    # Counts and sums are honest zeros; a ratio with no denominator is null.
    assert values["revenue"] == 0
    assert values["orders"] == 0
    assert values["active_customers"] == 0
    assert values["aov"] is None

    # Ratios with no denominator stay null instead of pretending to be 0%.
    assert series(client, headers, ws, "aov")["total"] is None


# --------------------------------------------------------------------------- #
# Authorisation and validation
# --------------------------------------------------------------------------- #


def test_unknown_metric_is_404(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    assert status(
        client, f"/api/v1/workspaces/{ws}/metrics/nope/series?{SPAN}", headers
    ) == 404


def test_metric_of_the_other_business_model_is_404(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    b2c = create_workspace(client, headers, name="Retail", model="b2c")["id"]
    b2b = create_workspace(client, headers, name="SaaS", model="b2b")["id"]

    assert status(client, f"/api/v1/workspaces/{b2c}/metrics/mrr/series?{SPAN}", headers) == 404
    assert status(
        client, f"/api/v1/workspaces/{b2b}/metrics/revenue/series?{SPAN}", headers
    ) == 404
    # The scorecard validates every requested key the same way.
    assert status(
        client, f"/api/v1/workspaces/{b2c}/scorecard?{SPAN}&keys=mrr", headers
    ) == 404


def test_non_member_sees_404_not_403(client: TestClient) -> None:
    owner = register(client, "owner@example.com")
    ws = create_workspace(client, owner)["id"]
    outsider = register(client, "outsider@example.com")

    assert status(client, f"/api/v1/workspaces/{ws}/metrics", outsider) == 404
    assert status(client, f"/api/v1/workspaces/{ws}/metrics/revenue/series?{SPAN}", outsider) == 404
    assert status(client, f"/api/v1/workspaces/{ws}/scorecard?{SPAN}", outsider) == 404


def test_unauthenticated_requests_are_401(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    assert status(client, f"/api/v1/workspaces/{ws}/metrics") == 401
    assert status(client, f"/api/v1/workspaces/{ws}/metrics/revenue/series?{SPAN}") == 401


def test_viewer_may_read_everything_analytics_exposes(client: TestClient) -> None:
    owner = register(client, "owner@example.com")
    ws = create_workspace(client, owner)["id"]
    seed_b2c(ws)
    viewer = register(client, "viewer@example.com")
    added = client.post(
        f"/api/v1/workspaces/{ws}/members",
        json={"email": "viewer@example.com", "role": "viewer"},
        headers=owner,
    )
    assert added.status_code in (200, 201), added.text

    assert status(client, f"/api/v1/workspaces/{ws}/metrics", viewer) == 200
    assert status(
        client, f"/api/v1/workspaces/{ws}/metrics/revenue/series?{SPAN}", viewer
    ) == 200
    assert status(client, f"/api/v1/workspaces/{ws}/scorecard?{SPAN}", viewer) == 200


def test_invalid_parameters_are_422_with_a_message(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_b2c(ws)

    inverted = client.get(
        f"/api/v1/workspaces/{ws}/metrics/revenue/series?from={END}&to={START}",
        headers=headers,
    )
    assert inverted.status_code == 422
    assert "from" in inverted.json()["detail"]

    # `segment` does not exist for a B2C workspace.
    wrong_dim = client.get(
        f"/api/v1/workspaces/{ws}/metrics/revenue/series?{SPAN}&breakdown=segment",
        headers=headers,
    )
    assert wrong_dim.status_code == 422
    assert "channel" in wrong_dim.json()["detail"]  # actionable: lists valid ones

    # `revenue` has no acquisition breakdown even though the dimension exists.
    unsupported = client.get(
        f"/api/v1/workspaces/{ws}/metrics/revenue/series?{SPAN}&breakdown=acquisition",
        headers=headers,
    )
    assert unsupported.status_code == 422

    bad_granularity = client.get(
        f"/api/v1/workspaces/{ws}/metrics/revenue/series?{SPAN}&granularity=hour",
        headers=headers,
    )
    assert bad_granularity.status_code == 422

    # A 3-period moving average cannot fit a 7-day... it can; use a huge one.
    long_window = client.get(
        f"/api/v1/workspaces/{ws}/metrics/revenue/series?{SPAN}&moving_average=30",
        headers=headers,
    )
    assert long_window.status_code == 422
    assert "30" in long_window.json()["detail"]


def test_range_longer_than_five_years_is_refused(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    response = client.get(
        f"/api/v1/workspaces/{ws}/metrics/revenue/series?from=2019-01-01&to=2026-01-01",
        headers=headers,
    )
    assert response.status_code == 422
    assert "days" in response.json()["detail"]
