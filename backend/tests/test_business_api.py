"""Business Intelligence API: P&L, contribution reports and CSV export.

Numbers are hand-derived from the same seeds as the analytics suite, so the
statement, the waterfall reconciliation and the exported CSVs are pinned to
exact values.
"""

from __future__ import annotations

import csv
import io
from typing import Any

from fastapi.testclient import TestClient

from tests.conftest import create_workspace, register
from tests.test_analytics_api import SPAN, seed_b2b, seed_b2c


def get(client: TestClient, headers: dict[str, str], url: str):
    response = client.get(url, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def csv_rows(
    client: TestClient, headers: dict[str, str], ws: int, query: str
) -> tuple[Any, list[list[str]]]:
    response = client.get(
        f"/api/v1/workspaces/{ws}/analytics/export?{query}", headers=headers
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment; filename=" in response.headers["content-disposition"]
    reader = csv.reader(io.StringIO(response.text))
    rows = list(reader)
    return response.headers, rows


# --------------------------------------------------------------------------- #
# P&L — B2C
# --------------------------------------------------------------------------- #


def test_b2c_pnl_statement_is_hand_computable(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_b2c(ws)

    data = get(client, headers, f"/api/v1/workspaces/{ws}/pnl?{SPAN}")
    rows = {row["key"]: row for row in data["rows"]}

    assert data["business_model"] == "b2c"
    assert list(rows) == [
        "revenue",
        "cogs",
        "gross_margin",
        "margin_rate",
        "refunds",
        "net_revenue",
    ]
    assert rows["revenue"]["value"] == 250  # 110 + 80 + 60
    assert rows["cogs"]["value"] == 70  # 40 + 20 + 10
    assert rows["gross_margin"]["value"] == 180
    assert rows["margin_rate"]["value"] == 0.72  # 180 / 250
    assert rows["refunds"]["value"] == 50
    assert rows["net_revenue"]["value"] == 200  # 250 − 50

    # Previous period (Dec 25–31) is empty: absolute change equals the value,
    # growth from zero is undefined rather than infinite.
    assert rows["revenue"]["previous"] == 0
    assert rows["revenue"]["change"] == 250
    assert rows["revenue"]["change_pct"] is None
    assert rows["margin_rate"]["previous"] is None
    assert rows["margin_rate"]["change"] is None


def test_b2c_pnl_on_an_empty_workspace_is_zero_not_missing(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    data = get(client, headers, f"/api/v1/workspaces/{ws}/pnl?{SPAN}")
    rows = {row["key"]: row for row in data["rows"]}
    assert rows["revenue"]["value"] == 0
    assert rows["margin_rate"]["value"] is None  # no denominator → honest null


# --------------------------------------------------------------------------- #
# P&L — B2B MRR waterfall
# --------------------------------------------------------------------------- #


def test_b2b_waterfall_reconciles(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers, name="SaaS", model="b2b")["id"]
    seed_b2b(ws)

    data = get(client, headers, f"/api/v1/workspaces/{ws}/pnl?{SPAN}")
    rows = {row["key"]: row for row in data["rows"]}

    assert data["business_model"] == "b2b"
    assert list(rows) == [
        "beginning_mrr",
        "new_mrr",
        "churned_mrr",
        "net_new_mrr",
        "ending_mrr",
        "arr",
    ]
    # Acme: 500 from Jan 2 (live). Globex: 300 started Jan 3, churned Jan 6.
    assert rows["beginning_mrr"]["value"] == 0  # nothing live on Jan 1
    assert rows["new_mrr"]["value"] == 800  # 500 + 300 started in range
    assert rows["churned_mrr"]["value"] == 300  # Globex ended in range
    assert rows["net_new_mrr"]["value"] == 500
    assert rows["ending_mrr"]["value"] == 500  # only Acme live on Jan 7
    assert rows["arr"]["value"] == 6000  # 500 × 12

    # The invariant the waterfall promises, for any range:
    beginning = rows["beginning_mrr"]["value"]
    new = rows["new_mrr"]["value"]
    churned = rows["churned_mrr"]["value"]
    ending = rows["ending_mrr"]["value"]
    assert beginning + new - churned == ending


# --------------------------------------------------------------------------- #
# Contribution reports
# --------------------------------------------------------------------------- #


def test_revenue_by_product_ranks_and_shares(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_b2c(ws)

    data = get(client, headers, f"/api/v1/workspaces/{ws}/revenue-by-product?{SPAN}")
    assert data["total"] == 20  # one line: 2 × 10.00, tax-excluded like revenue
    assert data["items"] == [
        {"key": "SKU-1", "label": "Widget", "value": 20, "share": 1.0}
    ]

    limited = client.get(
        f"/api/v1/workspaces/{ws}/revenue-by-product?{SPAN}&limit=0", headers=headers
    )
    assert limited.status_code == 422  # actionable validation, not a crash


def test_mrr_by_account_ranked_for_b2b_only(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    b2c = create_workspace(client, headers, name="Retail", model="b2c")["id"]
    b2b = create_workspace(client, headers, name="SaaS", model="b2b")["id"]
    seed_b2b(b2b)

    data = get(client, headers, f"/api/v1/workspaces/{b2b}/mrr-by-account?{SPAN}")
    assert data["total"] == 500
    assert data["items"][0]["key"] == "Acme GmbH"
    assert data["items"][0]["share"] == 1.0

    # Cross-model misuse is a 404, not an empty chart.
    assert (
        client.get(
            f"/api/v1/workspaces/{b2b}/revenue-by-product?{SPAN}", headers=headers
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/workspaces/{b2c}/mrr-by-account?{SPAN}", headers=headers
        ).status_code
        == 404
    )


# --------------------------------------------------------------------------- #
# CSV export
# --------------------------------------------------------------------------- #


def test_export_pnl_csv_reflects_the_range(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_b2c(ws)

    _, rows = csv_rows(client, headers, ws, f"report=pnl&{SPAN}")
    assert rows[0] == ["row", "label", "value", "previous", "change", "change_pct"]
    by_key = {row[0]: row for row in rows[1:]}
    assert by_key["revenue"][2] == "250.0"
    assert by_key["net_revenue"][2] == "200.0"
    disposition = csv_rows(client, headers, ws, f"report=pnl&{SPAN}")[0][
        "content-disposition"
    ]
    assert "duo-pnl-2026-01-01_2026-01-07.csv" in disposition


def test_export_series_csv_uses_the_requested_granularity(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_b2c(ws)

    _, rows = csv_rows(
        client, headers, ws, f"report=series&metric=revenue&granularity=day&{SPAN}"
    )
    assert rows[0] == ["period", "revenue"]
    assert rows[1] == ["2026-01-01", "0.0"]
    assert len(rows) == 8  # header + seven days
    assert rows[5] == ["2026-01-05", "110.0"]

    _, weekly = csv_rows(
        client, headers, ws, f"report=series&metric=revenue&granularity=week&{SPAN}"
    )
    assert weekly[0] == ["period", "revenue"]
    assert len(weekly) == 3  # header + two ISO weeks


def test_export_scorecard_csv_matches_the_api(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_b2c(ws)

    _, rows = csv_rows(client, headers, ws, f"report=scorecard&{SPAN}")
    assert rows[0] == ["metric", "label", "value", "previous", "change", "change_pct"]
    by_key = {row[0]: row for row in rows[1:]}
    assert list(by_key) == ["revenue", "orders", "aov", "active_customers"]
    assert by_key["revenue"][2] == "250.0"
    assert by_key["aov"][2] == "83.33"

    # Explicit metric selection is validated like everywhere else (404).
    bad = client.get(
        f"/api/v1/workspaces/{ws}/analytics/export?report=scorecard&metric=mrr&{SPAN}",
        headers=headers,
    )
    assert bad.status_code == 404


def test_export_rejects_unknown_reports_and_missing_metrics(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]

    unknown = client.get(
        f"/api/v1/workspaces/{ws}/analytics/export?report=xlsx&{SPAN}", headers=headers
    )
    assert unknown.status_code == 422
    assert "scorecard" in unknown.json()["detail"]

    no_metric = client.get(
        f"/api/v1/workspaces/{ws}/analytics/export?report=series&{SPAN}", headers=headers
    )
    assert no_metric.status_code == 422
    assert "metric" in no_metric.json()["detail"]


def test_export_respects_authorisation(client: TestClient) -> None:
    owner = register(client, "owner@example.com")
    ws = create_workspace(client, owner)["id"]
    seed_b2c(ws)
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

    assert (
        client.get(f"/api/v1/workspaces/{ws}/pnl?{SPAN}", headers=viewer).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/workspaces/{ws}/analytics/export?report=pnl&{SPAN}",
            headers=viewer,
        ).status_code
        == 200
    )
    assert client.get(f"/api/v1/workspaces/{ws}/pnl?{SPAN}", headers=outsider).status_code == 404
    assert (
        client.get(
            f"/api/v1/workspaces/{ws}/analytics/export?report=pnl&{SPAN}",
            headers=outsider,
        ).status_code
        == 404
    )
    assert client.get(f"/api/v1/workspaces/{ws}/pnl?{SPAN}").status_code == 401
    assert (
        client.get(
            f"/api/v1/workspaces/{ws}/analytics/export?report=pnl&{SPAN}"
        ).status_code
        == 401
    )
