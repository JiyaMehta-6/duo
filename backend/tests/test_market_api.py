"""Market Intelligence API: competitors, gaps, local sentiment (Phase 7).

Sentiment expectations are hand-derived from the lexicon rules (ADR-021),
and the gap scores are computed by hand from the seeded coverage/demand so
the formula stays pinned.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal as D

from fastapi.testclient import TestClient

from app.db.session import SessionLocal
from app.models.base import utcnow
from app.models.events import Feature
from app.models.market import Competitor, CompetitorPrice, CompetitorProduct, ReviewSentiment
from app.services.sentiment import analyze
from tests.conftest import create_workspace, register


def get(client: TestClient, headers: dict[str, str], url: str):
    response = client.get(url, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def seed_market(workspace_id: int) -> dict[str, int]:
    """Two competitors, three products, two prices, three reviews.

    Features: sso offered by both (we ship it), dashboards by both (we only
    plan it), audit_logs by Acme alone (we have nothing).
    """
    db = SessionLocal()
    try:
        acme = Competitor(
            workspace_id=workspace_id,
            name="Acme Analytics",
            website="https://acme.example",
            positioning="Enterprise BI",
            evidence_source="import",
        )
        globex = Competitor(
            workspace_id=workspace_id,
            name="Globex Reports",
            evidence_source="manual",
            notes="Pricing from their public page",
        )
        db.add_all([acme, globex])
        db.flush()

        p_sso = CompetitorProduct(
            competitor_id=acme.id,
            name="Acme Insight",
            category="bi",
            features={"sso": True, "dashboards": True, "audit_logs": True},
            evidence_source="import",
        )
        p_dash = CompetitorProduct(
            competitor_id=acme.id,
            name="Acme Lite",
            category="bi",
            features={"sso": True, "dashboards": True, "audit_logs": False},
            evidence_source="manual",
        )
        p_globex = CompetitorProduct(
            competitor_id=globex.id,
            name="Globex Suite",
            category="bi",
            features={"sso": True, "dashboards": True, "audit_logs": False},
            evidence_source="public_data",
        )
        db.add_all([p_sso, p_dash, p_globex])
        db.flush()

        db.add_all(
            [
                CompetitorPrice(
                    competitor_product_id=p_sso.id,
                    plan_name="pro",
                    price_amount=D("49.00"),
                    billing_period="monthly",
                    currency="USD",
                    evidence_source="import",
                    recorded_at=datetime(2026, 1, 2, 9, 0),
                ),
                CompetitorPrice(
                    competitor_product_id=p_sso.id,
                    plan_name="pro",
                    price_amount=D("59.00"),
                    billing_period="monthly",
                    currency="USD",
                    evidence_source="import",
                    recorded_at=datetime(2026, 1, 10, 9, 0),
                ),
            ]
        )

        db.add_all(
            [
                Feature(workspace_id=workspace_id, key="sso", name="SSO", stage="released"),
                Feature(workspace_id=workspace_id, key="dashboards", name="Dashboards", stage="planned"),
            ]
        )

        # Reviews are stamped "now" so they always fall inside the default
        # reporting range; +1s/+2s keeps the newest-first order deterministic.
        stamped = utcnow()
        db.add_all(
            [
                ReviewSentiment(
                    workspace_id=workspace_id,
                    competitor_product_id=p_sso.id,
                    source="import",
                    review_text="Great product, very intuitive",
                    rating=5.0,
                    sentiment_score=1.0,
                    sentiment_label="positive",
                    themes=["usability"],
                    recorded_at=stamped,
                ),
                ReviewSentiment(
                    workspace_id=workspace_id,
                    competitor_product_id=None,
                    source="manual",
                    review_text="Not good, confusing and slow",
                    rating=1.0,
                    sentiment_score=-1.0,
                    sentiment_label="negative",
                    themes=["performance", "usability"],
                    recorded_at=datetime.fromtimestamp(stamped.timestamp() + 1),
                ),
                ReviewSentiment(
                    workspace_id=workspace_id,
                    competitor_product_id=None,
                    source="manual",
                    review_text="The box arrived Tuesday",
                    rating=3.0,
                    sentiment_score=0.0,
                    sentiment_label="neutral",
                    themes=[],
                    recorded_at=datetime.fromtimestamp(stamped.timestamp() + 2),
                ),
            ]
        )
        db.commit()
        return {"p_sso": p_sso.id, "p_dash": p_dash.id, "p_globex": p_globex.id}
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# The local scorer (unit level)
# --------------------------------------------------------------------------- #


def test_sentiment_analyzer_applies_the_documented_rules() -> None:
    assert analyze("Great product, works perfectly").score == 1.0
    assert analyze("Great product, works perfectly").label == "positive"
    # Negation inside the two-token window flips the value.
    assert analyze("not good").score == -1.0
    assert analyze("not good").label == "negative"
    # Intensifier scales the contribution before normalising.
    assert analyze("very slow").score == -1.0
    # A neutral sentence scores exactly 0 with no themes.
    neutral = analyze("The box arrived Tuesday")
    assert neutral.score == 0.0
    assert neutral.label == "neutral"
    assert neutral.themes == ()
    # Mixed evidence cancels out rather than pretending to be positive.
    assert analyze("good but slow").score == 0.0
    # Themes are keyword-driven and repeatable.
    assert analyze("The pricing is confusing").themes == ("pricing", "usability")


# --------------------------------------------------------------------------- #
# Competitors + pricing / feature matrix
# --------------------------------------------------------------------------- #


def test_competitors_report_products_prices_and_evidence(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_market(ws)

    data = get(client, headers, f"/api/v1/workspaces/{ws}/competitors")
    assert [row["name"] for row in data["competitors"]] == ["Acme Analytics", "Globex Reports"]
    acme, globex = data["competitors"]
    assert acme["evidence_source"] == "import"
    assert globex["evidence_source"] == "manual"
    assert [p["name"] for p in acme["products"]] == ["Acme Insight", "Acme Lite"]

    insight = acme["products"][0]
    assert insight["features"] == {"sso": True, "dashboards": True, "audit_logs": True}
    # Latest price point wins: 59 recorded after 49.
    assert insight["price"]["price_amount"] == 59.0
    assert insight["price"]["evidence_source"] == "import"
    assert insight["reviews"] == 1
    assert insight["avg_sentiment"] == 1.0
    # Globex Suite has no price point — reported as null, never a zero.
    assert globex["products"][0]["price"] is None

    assert data["products"] == 3
    assert data["price_points"] == 2
    assert data["totals"] == {"manual": 2, "import": 4, "public_data": 1}


def test_competitors_is_empty_not_broken_without_data(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    data = get(client, headers, f"/api/v1/workspaces/{ws}/competitors")
    assert data["competitors"] == []
    assert data["totals"] == {"manual": 0, "import": 0, "public_data": 0}


# --------------------------------------------------------------------------- #
# Feature gaps
# --------------------------------------------------------------------------- #


def test_feature_gaps_score_coverage_and_demand_by_hand(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_market(ws)

    data = get(client, headers, f"/api/v1/workspaces/{ws}/feature-gaps")
    assert data["competitor_products"] == 3
    assert data["reviews"] == 3
    assert data["our_features"] == [
        {"key": "dashboards", "name": "Dashboards", "stage": "planned"},
        {"key": "sso", "name": "SSO", "stage": "released"},
    ]

    # sso ships → never a gap. Remaining: dashboards (both competitors, we
    # only plan it) and audit_logs (Acme only, we have nothing).
    assert [gap["key"] for gap in data["gaps"]] == ["dashboards", "audit_logs"]

    dashboards = data["gaps"][0]
    assert dashboards["competitor_share"] == 1.0  # 2 of 2 competitors
    assert dashboards["our_stage"] == "planned"
    assert dashboards["demand"] == 0.0  # no review mentions dashboards
    # 0.6 · 1.0 + 0.4 · 0 = 0.6
    assert dashboards["opportunity"] == 0.6

    audit = data["gaps"][1]
    assert audit["competitor_share"] == 0.5  # 1 of 2 competitors
    assert audit["our_stage"] is None
    assert audit["demand"] == 0.0
    assert audit["opportunity"] == 0.3  # 0.6 · 0.5

    # With no reviews at all the demand term is an honest null, not a zero.
    db = SessionLocal()
    try:
        db.query(ReviewSentiment).filter(ReviewSentiment.workspace_id == ws).delete()
        db.commit()
    finally:
        db.close()
    without_reviews = get(client, headers, f"/api/v1/workspaces/{ws}/feature-gaps")
    assert without_reviews["reviews"] == 0
    assert all(gap["demand"] is None for gap in without_reviews["gaps"])
    assert without_reviews["gaps"][0]["opportunity"] == 0.6  # coverage alone


# --------------------------------------------------------------------------- #
# Sentiment report + review capture
# --------------------------------------------------------------------------- #


def test_sentiment_report_aggregates_labels_themes_and_products(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    ids = seed_market(ws)

    data = get(client, headers, f"/api/v1/workspaces/{ws}/sentiment")
    assert data["reviews"] == 3
    assert data["avg_score"] == 0.0  # (1 + −1 + 0) ÷ 3
    assert data["labels"] == {"positive": 1, "neutral": 1, "negative": 1}
    assert data["themes"] == [
        {"theme": "usability", "reviews": 2, "share": 0.6667},
        {"theme": "performance", "reviews": 1, "share": 0.3333},
    ]
    assert data["products"] == [
        {
            "competitor_product_id": ids["p_sso"],
            "product": "Acme Insight",
            "reviews": 1,
            "avg_score": 1.0,
        },
        {"competitor_product_id": None, "product": None, "reviews": 2, "avg_score": -0.5},
    ]
    assert len(data["recent"]) == 3

    # Filtering to one product narrows the report.
    one = get(client, headers, f"/api/v1/workspaces/{ws}/sentiment?product_id={ids['p_sso']}")
    assert one["reviews"] == 1
    assert one["avg_score"] == 1.0


def test_creating_a_review_runs_the_local_analyser(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    ids = seed_market(ws)

    response = client.post(
        f"/api/v1/workspaces/{ws}/reviews",
        json={
            "review_text": "The export feature is missing and support was unhelpful",
            "rating": 2.0,
            "competitor_product_id": ids["p_dash"],
            "source": "import",
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["sentiment_label"] == "negative"
    assert body["sentiment_score"] < 0
    assert set(body["themes"]) == {"features", "support"}
    assert body["product"] == "Acme Lite"
    assert body["source"] == "import"

    # The report now includes it (4 reviews).
    data = get(client, headers, f"/api/v1/workspaces/{ws}/sentiment")
    assert data["reviews"] == 4

    # A product from another workspace is a 404, and empty text is a 422.
    other = create_workspace(client, headers, name="Other", model="b2b")["id"]
    assert (
        client.post(
            f"/api/v1/workspaces/{other}/reviews",
            json={"review_text": "hi", "competitor_product_id": ids["p_sso"]},
            headers=headers,
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/workspaces/{ws}/reviews",
            json={"review_text": "   "},
            headers=headers,
        ).status_code
        == 422
    )


def test_market_endpoints_respect_authorisation(client: TestClient) -> None:
    owner = register(client, "owner@example.com")
    ws = create_workspace(client, owner)["id"]
    seed_market(ws)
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

    assert client.get(f"/api/v1/workspaces/{ws}/competitors", headers=viewer).status_code == 200
    assert client.get(f"/api/v1/workspaces/{ws}/competitors", headers=outsider).status_code == 404
    assert client.get(f"/api/v1/workspaces/{ws}/competitors").status_code == 401
    # Writing a review needs data:write — a viewer gets 403, not a silent save.
    assert (
        client.post(
            f"/api/v1/workspaces/{ws}/reviews",
            json={"review_text": "nice"},
            headers=viewer,
        ).status_code
        == 403
    )
