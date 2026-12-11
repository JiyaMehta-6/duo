"""Product Intelligence API: engagement, funnels, adoption, retention.

All expectations are hand-derived from the event seed below (nine events,
two subjects, four sessions), so bucketing, ordering rules, rate denominators
and the null-not-zero policy are pinned to exact values.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from fastapi.testclient import TestClient

from app.db.session import SessionLocal
from app.models.b2b import Account
from app.models.commerce import Customer
from app.models.enums import AccountStatus
from app.models.events import Event, Feature, FeatureEvent
from tests.conftest import create_workspace, register
from tests.test_analytics_api import SPAN

D = Decimal


def get(client: TestClient, headers: dict[str, str], url: str):
    response = client.get(url, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def seed_events(workspace_id: int) -> None:
    """Two buyers, nine events, four sessions across 2026-01-01…07.

    alice: signup(1st, s1) login(1st, s1) page_view(3rd, s2) purchase(3rd, s2)
           page_view(7th, s3)          → 5 events, 3 sessions
    bob:   page_view(2nd, s4) add_to_cart(2nd, s4) purchase(2nd, s4)
           page_view(5th, s4)          → 4 events, 1 session
    """
    db = SessionLocal()
    try:
        alice = Customer(workspace_id=workspace_id, email="alice@example.com")
        bob = Customer(workspace_id=workspace_id, email="bob@example.com")
        db.add_all([alice, bob])
        db.flush()

        rows = [
            # customer, type, occurred_at, session
            (alice, "signup", datetime(2026, 1, 1, 9, 0), "s1"),
            (alice, "login", datetime(2026, 1, 1, 9, 1), "s1"),
            (alice, "page_view", datetime(2026, 1, 3, 10, 0), "s2"),
            (alice, "purchase", datetime(2026, 1, 3, 12, 0), "s2"),
            (alice, "page_view", datetime(2026, 1, 7, 18, 0), "s3"),
            (bob, "page_view", datetime(2026, 1, 2, 10, 0), "s4"),
            (bob, "add_to_cart", datetime(2026, 1, 2, 11, 0), "s4"),
            (bob, "purchase", datetime(2026, 1, 2, 20, 0), "s4"),
            (bob, "page_view", datetime(2026, 1, 5, 8, 0), "s4"),
        ]
        for customer, event_type, occurred_at, session in rows:
            db.add(
                Event(
                    workspace_id=workspace_id,
                    customer_id=customer.id,
                    event_type=event_type,
                    occurred_at=occurred_at,
                    session_id=session,
                )
            )
        db.commit()
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# Engagement
# --------------------------------------------------------------------------- #


def test_engagement_is_hand_computable(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_events(ws)

    data = get(client, headers, f"/api/v1/workspaces/{ws}/engagement?{SPAN}")
    assert data["events"] == 9
    assert data["active_subjects"] == 2
    assert data["total_subjects"] == 2
    # Daily distinct subjects: 1,1,1,0,1,0,1 over seven days.
    assert data["avg_dau"] == 0.7143  # 5/7
    assert data["peak_dau"] == 1
    assert data["wau"] == 2
    assert data["mau"] == 2
    assert data["stickiness"] == 0.3571  # (5/7) ÷ 2
    assert data["engagement_rate"] == 1.0
    # Only alice's first event ever was a signup, and she kept going.
    assert data["signup_subjects"] == 1
    assert data["activated_subjects"] == 1
    assert data["activation_rate"] == 1.0


def test_engagement_on_an_empty_workspace_is_null_not_zero(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    data = get(client, headers, f"/api/v1/workspaces/{ws}/engagement?{SPAN}")
    assert data["events"] == 0
    assert data["avg_dau"] == 0
    assert data["peak_dau"] == 0
    assert data["stickiness"] is None
    assert data["engagement_rate"] is None  # no subjects → undefined, not 0
    assert data["activation_rate"] is None


# --------------------------------------------------------------------------- #
# Funnels
# --------------------------------------------------------------------------- #


def test_default_b2c_funnel_counts_ordered_progression(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_events(ws)

    data = get(client, headers, f"/api/v1/workspaces/{ws}/funnel?{SPAN}")
    steps = {step["key"]: step for step in data["steps"]}
    assert list(steps) == ["page_view", "add_to_cart", "checkout", "purchase"]
    # Both subjects saw a page_view; only bob reached add_to_cart (alice has
    # no cart event, so her later purchase never counts for a missing step);
    # nobody checked out.
    assert steps["page_view"]["subjects"] == 2
    assert steps["page_view"]["conversion"] == 1.0
    assert steps["add_to_cart"]["subjects"] == 1
    assert steps["add_to_cart"]["conversion"] == 0.5
    assert steps["add_to_cart"]["overall"] == 0.5
    assert steps["checkout"]["subjects"] == 0
    assert steps["checkout"]["conversion"] == 0.0
    assert steps["purchase"]["subjects"] == 0
    assert steps["purchase"]["conversion"] is None  # 0 ÷ 0 is undefined
    assert steps["purchase"]["overall"] == 0.0


def test_custom_funnel_steps_and_validation(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_events(ws)

    data = get(
        client, headers, f"/api/v1/workspaces/{ws}/funnel?steps=page_view,purchase&{SPAN}"
    )
    assert [step["key"] for step in data["steps"]] == ["page_view", "purchase"]
    assert data["steps"][1]["subjects"] == 2  # both bought after viewing
    assert data["steps"][1]["conversion"] == 1.0

    single = client.get(
        f"/api/v1/workspaces/{ws}/funnel?steps=page_view&{SPAN}", headers=headers
    )
    assert single.status_code == 422
    assert "2 and 8" in single.json()["detail"]

    duplicate = client.get(
        f"/api/v1/workspaces/{ws}/funnel?steps=login,login&{SPAN}", headers=headers
    )
    assert duplicate.status_code == 422
    assert "distinct" in duplicate.json()["detail"]


def test_default_b2b_funnel_is_signup_login_feature_used(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers, name="SaaS", model="b2b")["id"]
    data = get(client, headers, f"/api/v1/workspaces/{ws}/funnel?{SPAN}")
    assert [step["key"] for step in data["steps"]] == ["signup", "login", "feature_used"]
    assert all(step["subjects"] == 0 for step in data["steps"])


# --------------------------------------------------------------------------- #
# Retention + sessions
# --------------------------------------------------------------------------- #


def test_weekly_retention_and_session_stats(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_events(ws)

    data = get(client, headers, f"/api/v1/workspaces/{ws}/retention?{SPAN}")
    sessions = data["sessions"]
    assert sessions["sessions"] == 4  # s1…s4
    assert sessions["events_per_session"] == 2.25  # 9 events ÷ 4 sessions
    assert sessions["sessions_per_subject"] == 2.0  # 4 sessions ÷ 2 subjects

    # Jan 1 2026 is a Thursday → the range spans ISO weeks 2026-W01 and
    # 2026-W02; both subjects first appear in W01 and are active in both.
    (row,) = data["retention"]
    assert row["cohort"] == "2026-W01"
    assert row["size"] == 2
    assert row["periods"] == [
        {"offset": 0, "active": 2, "retention": 1.0},
        {"offset": 1, "active": 2, "retention": 1.0},
    ]


# --------------------------------------------------------------------------- #
# Feature adoption (B2B)
# --------------------------------------------------------------------------- #


def test_feature_adoption_ranks_usage_and_includes_unused(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers, name="SaaS", model="b2b")["id"]

    db = SessionLocal()
    try:
        acme = Account(
            workspace_id=ws, name="Acme GmbH", segment="mid", status=AccountStatus.ACTIVE
        )
        globex = Account(
            workspace_id=ws, name="Globex Inc", segment="smb", status=AccountStatus.ACTIVE
        )
        db.add_all([acme, globex])
        db.flush()
        dashboards = Feature(workspace_id=ws, key="dashboards", name="Dashboards")
        exports = Feature(workspace_id=ws, key="exports", name="Exports")
        db.add_all([dashboards, exports])
        db.flush()
        db.add_all(
            [
                FeatureEvent(
                    workspace_id=ws,
                    feature_id=dashboards.id,
                    account_id=acme.id,
                    occurred_at=datetime(2026, 1, 3, 9, 0),
                    usage_count=3,
                ),
                FeatureEvent(
                    workspace_id=ws,
                    feature_id=dashboards.id,
                    account_id=acme.id,
                    occurred_at=datetime(2026, 1, 4, 9, 0),
                    usage_count=2,
                ),
                FeatureEvent(
                    workspace_id=ws,
                    feature_id=dashboards.id,
                    account_id=globex.id,
                    occurred_at=datetime(2026, 1, 5, 9, 0),
                    usage_count=1,
                ),
            ]
        )
        db.commit()
    finally:
        db.close()

    data = get(client, headers, f"/api/v1/workspaces/{ws}/feature-adoption?{SPAN}")
    assert data["total_accounts"] == 2
    dash, unused = data["features"]
    assert dash["key"] == "dashboards"
    assert dash["usage"] == 6  # 3 + 2 + 1
    assert dash["accounts"] == 2  # both accounts used it
    assert dash["adoption_rate"] == 1.0
    # A feature with no usage in the range is reported honestly as zero.
    assert unused["key"] == "exports"
    assert unused["usage"] == 0
    assert unused["adoption_rate"] == 0.0


def test_feature_adoption_is_b2b_only(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    b2c = create_workspace(client, headers, name="Retail", model="b2c")["id"]
    assert (
        client.get(
            f"/api/v1/workspaces/{b2c}/feature-adoption?{SPAN}", headers=headers
        ).status_code
        == 404
    )


# --------------------------------------------------------------------------- #
# Authorisation
# --------------------------------------------------------------------------- #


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

    assert (
        client.get(f"/api/v1/workspaces/{ws}/engagement?{SPAN}", headers=viewer).status_code
        == 200
    )
    assert (
        client.get(f"/api/v1/workspaces/{ws}/engagement?{SPAN}", headers=outsider).status_code
        == 404
    )
    assert client.get(f"/api/v1/workspaces/{ws}/engagement?{SPAN}").status_code == 401
