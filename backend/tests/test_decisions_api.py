"""Decision Intelligence API: rule scans, lifecycle, outcomes (Phase 10).

Every expected number here is derived by hand from the published rule
thresholds and lifecycle map (ADR-024): the -10 % / +20 % trend alerts with
their priority bands, the 3.5 modified z-score on a hand-built series, the
0.6 churn label on buyers with known order histories, and the exact
`detected → reviewed → accepted → implemented` transition rules.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, timedelta
from decimal import Decimal as D

from fastapi.testclient import TestClient

from app.db.session import SessionLocal
from app.models.commerce import Customer, Transaction, TransactionStatus
from app.models.decisions import Recommendation
from app.models.enums import BusinessModel, Priority, RecommendationStatus
from app.services.rules import (
    CONFIDENCE,
    RULES,
    TRANSITIONS,
    evaluated_rules,
)
from tests.conftest import create_workspace, register

# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def get(client: TestClient, headers: dict[str, str], url: str):
    response = client.get(url, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def patch(client: TestClient, headers: dict[str, str], url: str, body: dict):
    response = client.patch(url, json=body, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def scan(client: TestClient, headers: dict[str, str], ws: int, range_query: str = "") -> dict:
    response = client.post(
        f"/api/v1/workspaces/{ws}/decisions/scan{range_query}", headers=headers
    )
    assert response.status_code == 200, response.text
    return response.json()


def rule_of(finding: dict) -> str:
    return str(finding["evidence"]["rule"])


def seed_daily(workspace_id: int, values: Sequence[float], start: date = date(2026, 1, 1)) -> None:
    """One paid order per consecutive day from `start`; revenue = value."""
    db = SessionLocal()
    try:
        customer = Customer(
            workspace_id=workspace_id,
            email="buyer@example.com",
            acquisition_date=start,
        )
        db.add(customer)
        db.flush()
        for index, value in enumerate(values):
            db.add(
                Transaction(
                    workspace_id=workspace_id,
                    order_number=f"SO-{workspace_id}-{index}",
                    customer_id=customer.id,
                    ordered_at=datetime(start.year, start.month, start.day, 9, 0)
                    + timedelta(days=index),
                    status=TransactionStatus.PAID,
                    total=D(str(value)),
                    tax=D("0.00"),
                )
            )
        db.commit()
    finally:
        db.close()


def seed_buyers(workspace_id: int) -> None:
    """One dormant buyer (single order on day 1 of Jan–Mar 2026) and one
    active buyer (orders on the last two days)."""
    db = SessionLocal()
    try:
        dormant = Customer(
            workspace_id=workspace_id,
            email="dormant@example.com",
            acquisition_date=date(2026, 1, 1),
        )
        active = Customer(
            workspace_id=workspace_id,
            email="active@example.com",
            acquisition_date=date(2026, 3, 30),
        )
        db.add_all([dormant, active])
        db.flush()
        orders = [
            (dormant, datetime(2026, 1, 1, 9, 0), "100.00"),
            (active, datetime(2026, 3, 30, 9, 0), "100.00"),
            (active, datetime(2026, 3, 31, 9, 0), "100.00"),
        ]
        for index, (customer, when, total) in enumerate(orders):
            db.add(
                Transaction(
                    workspace_id=workspace_id,
                    order_number=f"SO-C{workspace_id}-{index}",
                    customer_id=customer.id,
                    ordered_at=when,
                    status=TransactionStatus.PAID,
                    total=D(total),
                    tax=D("0.00"),
                )
            )
        db.commit()
    finally:
        db.close()


def seed_dormant_buyers(workspace_id: int, count: int) -> None:
    """`count` buyers who each paid once on 2026-01-01 and never again."""
    db = SessionLocal()
    try:
        for index in range(count):
            customer = Customer(
                workspace_id=workspace_id,
                email=f"dormant{index}@example.com",
                acquisition_date=date(2026, 1, 1),
            )
            db.add(customer)
            db.flush()
            db.add(
                Transaction(
                    workspace_id=workspace_id,
                    order_number=f"SO-D{workspace_id}-{index}",
                    customer_id=customer.id,
                    ordered_at=datetime(2026, 1, 1, 9, 0),
                    status=TransactionStatus.PAID,
                    total=D("100.00"),
                    tax=D("0.00"),
                )
            )
        db.commit()
    finally:
        db.close()


def make_recommendation(workspace_id: int, **overrides) -> int:
    """Insert one recommendation directly (the scan path is tested above)."""
    db = SessionLocal()
    try:
        rec = Recommendation(
            workspace_id=workspace_id,
            title=overrides.pop("title", "Fix onboarding drop-off"),
            **overrides,
        )
        db.add(rec)
        db.commit()
        return int(rec.id)
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# The rules (unit level)
# --------------------------------------------------------------------------- #


def test_transition_map_is_closed_and_rules_are_model_aware() -> None:
    valid = {str(value) for value in RecommendationStatus}
    # Every allowed target is a real status, and the terminal states move nowhere.
    for current, targets in TRANSITIONS.items():
        assert current in valid
        for target in targets:
            assert target in valid
    assert TRANSITIONS["rejected"] == ()
    assert TRANSITIONS["outcome_measured"] == ()
    assert TRANSITIONS["implemented"] == ()  # outcome recording only (ADR-024)

    assert set(RULES) == set(CONFIDENCE)
    assert all(0 < strength <= 1 for strength in CONFIDENCE.values())
    # B2B skips buyer churn: account health covers subscription churn instead.
    assert evaluated_rules(BusinessModel.B2C) == RULES
    b2b_rules = evaluated_rules(BusinessModel.B2B)
    assert "churn_risk" not in b2b_rules and len(b2b_rules) == 3


# --------------------------------------------------------------------------- #
# Scan: hand-computed rule triggers
# --------------------------------------------------------------------------- #


def test_decline_rule_fires_on_a_hand_computed_drop(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    # 100/day for 10 days, then 50/day for 10 days: (500 - 1000) / 1000 = -50 %.
    seed_daily(ws, [100] * 10 + [50] * 10)

    result = scan(client, headers, ws, "?from=2026-01-11&to=2026-01-20")
    assert result["created_count"] == 1
    assert result["skipped_count"] == 0
    assert result["rules"] == list(RULES)
    assert "never duplicates advice" in result["note"]

    finding = result["created"][0]
    assert rule_of(finding) == "revenue_decline"
    assert finding["title"] == "Revenue fell 50% versus the previous period"
    # -50 % is past the -25 % critical band.
    assert finding["priority"] == "critical"
    assert finding["confidence"] == CONFIDENCE["revenue_decline"]
    metric = finding["supporting_metrics"][0]
    assert metric["name"] == "revenue"
    assert (metric["value"], metric["reference"], metric["change"]) == (500, 1000, -0.5)
    assert "2026-01-01" in metric["note"] and "2026-01-10" in metric["note"]
    facts = finding["evidence"]["facts"]
    assert facts["growth"] == -0.5 and facts["threshold"] == -0.1
    assert facts["current"] == 500 and facts["previous"] == 1000
    assert finding["evidence"]["range"] == {"from": "2026-01-11", "to": "2026-01-20"}
    assert finding["status"] == "detected"
    assert finding["allowed_transitions"] == ["reviewed", "rejected"]
    assert finding["resolved_at"] is None

    # The detail endpoint round-trips the same evidence.
    detail = get(
        client, headers, f"/api/v1/workspaces/{ws}/decisions/recommendations/{finding['id']}"
    )
    assert detail["evidence"]["rule"] == "revenue_decline"
    assert detail["supporting_metrics"][0]["value"] == 500
    assert detail["problem_detected"].startswith(
        "Revenue reached 500.00 against 1,000.00"
    )


def test_growth_rule_fires_as_a_ranked_opportunity(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    # (1500 - 1000) / 1000 = +50 %, right at the 'high' band (>= +50 %).
    seed_daily(ws, [100] * 10 + [150] * 10)

    result = scan(client, headers, ws, "?from=2026-01-11&to=2026-01-20")
    assert result["created_count"] == 1
    finding = result["created"][0]
    assert rule_of(finding) == "revenue_growth"
    assert finding["title"] == "Revenue grew 50% versus the previous period"
    assert finding["priority"] == "high"
    assert finding["confidence"] == CONFIDENCE["revenue_growth"]
    assert "Double down" in finding["suggested_action"]
    assert finding["supporting_metrics"][0]["change"] == 0.5
    assert finding["evidence"]["facts"]["threshold"] == 0.2


def test_a_modest_shift_stays_silent(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    # +5 % is inside the -10 % / +20 % dead band: nothing to recommend.
    seed_daily(ws, [100] * 10 + [105] * 10)

    result = scan(client, headers, ws, "?from=2026-01-11&to=2026-01-20")
    assert result["created_count"] == 0
    assert result["skipped_count"] == 0

    listed = get(client, headers, f"/api/v1/workspaces/{ws}/decisions/recommendations")
    assert listed["total"] == 0 and listed["items"] == []
    summary = get(client, headers, f"/api/v1/workspaces/{ws}/decisions/summary")
    assert summary["total"] == 0
    assert summary["usefulness_rate"] is None
    assert summary["avg_metric_delta"] is None


def test_anomaly_rule_flags_a_spike_with_its_z_score(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    # Six tight cycles of 100/101/99, then one 500 spike: median 100, MAD 1,
    # so z(500) = 0.6745 * (500 - 100) / 1 = 269.8 and nothing else flags.
    seed_daily(ws, [100, 101, 99] * 6 + [100, 500])

    result = scan(client, headers, ws, "?from=2026-01-01&to=2026-01-20")
    assert result["created_count"] == 1
    finding = result["created"][0]
    assert rule_of(finding) == "metric_anomaly"
    # A spike above the median is a medium-priority opportunity to inspect.
    assert finding["priority"] == "medium"
    assert finding["title"] == "Revenue spiked to 500.00 on 2026-01-20"
    assert finding["confidence"] == CONFIDENCE["metric_anomaly"]
    metric = finding["supporting_metrics"][0]
    assert (metric["value"], metric["reference"], metric["change"]) == (500, 100, 269.8)
    assert metric["note"] == "period 2026-01-20"
    facts = finding["evidence"]["facts"]
    assert facts["threshold"] == 3.5
    assert facts["median"] == 100 and facts["mad"] == 1
    assert facts["flagged"] == [{"period": "2026-01-20", "value": 500, "z": 269.8}]


def test_churn_rule_counts_high_risk_buyers_and_b2b_skips_it(
    client: TestClient,
) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_buyers(ws)

    result = scan(client, headers, ws, "?from=2026-01-01&to=2026-03-31")
    # The spike day (one 100 order among 87 zeros) also flags as an anomaly,
    # so the scan creates exactly those two findings.
    assert result["created_count"] == 2
    assert result["skipped_count"] == 0

    churn = next(item for item in result["created"] if rule_of(item) == "churn_risk")
    # 1 of 2 buyers is high risk (0.7344 = 0.5*89/90 + 0.3*(1 - 1/5)); under
    # 3 at-risk buyers the priority is 'high', not 'critical'.
    metric = churn["supporting_metrics"][0]
    assert (metric["value"], metric["reference"]) == (1, 2)
    assert metric["change"] == 0.7344
    assert churn["priority"] == "high"
    assert churn["title"] == "1 buyer at high churn risk"
    facts = churn["evidence"]["facts"]
    assert facts["high_risk"] == 1 and facts["scored"] == 2
    assert facts["at_risk_value"] == 100
    assert facts["weights"] == {"recency": 0.5, "frequency": 0.3, "cadence": 0.2}
    assert "heuristic" in churn["problem_detected"]

    # B2B: the churn rule is not evaluated at all (ADR-024).
    b2b = create_workspace(client, headers, name="B2B", model="b2b")["id"]
    b2b_result = scan(client, headers, b2b, "?from=2026-01-01&to=2026-03-31")
    assert "churn_risk" not in b2b_result["rules"]
    assert len(b2b_result["rules"]) == 3
    assert b2b_result["created_count"] == 0  # no subscriptions -> no MRR change


def test_priority_bands_are_hand_computed(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    # -15 % is a decline but not past the -25 % critical band.
    seed_daily(ws, [100] * 10 + [85] * 10)
    result = scan(client, headers, ws, "?from=2026-01-11&to=2026-01-20")
    assert result["created_count"] == 1
    assert result["created"][0]["priority"] == "high"

    # +25 % is an opportunity but under the +50 % 'high' band.
    seed_daily(ws, [100] * 10 + [125] * 10, start=date(2026, 2, 1))
    result = scan(client, headers, ws, "?from=2026-02-11&to=2026-02-20")
    growth = next(item for item in result["created"] if rule_of(item) == "revenue_growth")
    assert growth["priority"] == "medium"

    # Three at-risk buyers is a critical churn finding.
    heavy = create_workspace(client, headers, name="Churn heavy")["id"]
    seed_dormant_buyers(heavy, 3)
    result = scan(client, headers, heavy, "?from=2026-01-01&to=2026-03-31")
    churn = next(item for item in result["created"] if rule_of(item) == "churn_risk")
    assert churn["priority"] == "critical"
    assert churn["supporting_metrics"][0]["value"] == 3
    assert churn["title"] == "3 buyers at high churn risk"


def test_scan_is_idempotent_while_a_rule_stays_open(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_daily(ws, [100] * 10 + [50] * 10)
    query = "?from=2026-01-11&to=2026-01-20"

    first = scan(client, headers, ws, query)
    assert first["created_count"] == 1

    second = scan(client, headers, ws, query)
    assert second["created_count"] == 0
    assert second["skipped_count"] == 1  # the open decline blocks a duplicate
    listed = get(client, headers, f"/api/v1/workspaces/{ws}/decisions/recommendations")
    assert listed["total"] == 1

    # Once the recommendation is rejected the rule may fire again.
    rec_id = first["created"][0]["id"]
    patch(
        client,
        headers,
        f"/api/v1/workspaces/{ws}/decisions/recommendations/{rec_id}",
        {"status": "rejected"},
    )
    third = scan(client, headers, ws, query)
    assert third["created_count"] == 1
    listed = get(client, headers, f"/api/v1/workspaces/{ws}/decisions/recommendations")
    assert listed["total"] == 2


# --------------------------------------------------------------------------- #
# Lifecycle and outcomes
# --------------------------------------------------------------------------- #


def test_lifecycle_walks_detected_to_outcome_measured(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    rec_id = make_recommendation(ws)
    base = f"/api/v1/workspaces/{ws}/decisions/recommendations/{rec_id}"

    detail = get(client, headers, base)
    assert detail["status"] == "detected"
    assert detail["allowed_transitions"] == ["reviewed", "rejected"]
    assert detail["outcomes"] == [] and detail["resolved_at"] is None

    detail = patch(client, headers, base, {"status": "reviewed"})
    assert detail["allowed_transitions"] == ["accepted", "rejected"]
    detail = patch(client, headers, base, {"status": "accepted"})
    assert detail["allowed_transitions"] == ["implemented", "rejected"]
    detail = patch(client, headers, base, {"status": "implemented"})
    # implemented advances only through a recorded outcome.
    assert detail["allowed_transitions"] == []

    response = client.post(
        f"{base}/outcomes",
        json={
            "was_useful": True,
            "metric_name": "activation_rate",
            "metric_before": 40,
            "metric_after": 55,
            "notes": "Onboarding checklist shipped",
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "outcome_measured"
    assert body["resolved_at"] is not None
    assert len(body["outcomes"]) == 1
    outcome = body["outcomes"][0]
    assert outcome["was_useful"] is True
    assert outcome["delta"] == 15  # 55 - 40, computed server-side
    assert outcome["metric_name"] == "activation_rate"
    assert body["allowed_transitions"] == []


def test_invalid_transitions_are_refused_with_the_allowed_list(
    client: TestClient,
) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    base = f"/api/v1/workspaces/{ws}/decisions/recommendations"

    rec_id = make_recommendation(ws)
    response = client.patch(
        f"{base}/{rec_id}", json={"status": "implemented"}, headers=headers
    )
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail == "Invalid transition 'detected' → 'implemented'. Allowed: reviewed, rejected."

    response = client.patch(f"{base}/{rec_id}", json={"status": "detected"}, headers=headers)
    assert response.status_code == 422
    assert "already 'detected'" in response.json()["detail"]

    # Pydantic refuses unknown statuses outright.
    response = client.patch(f"{base}/{rec_id}", json={"status": "bogus"}, headers=headers)
    assert response.status_code == 422

    # rejected is terminal.
    patch(client, headers, f"{base}/{rec_id}", {"status": "rejected"})
    response = client.patch(f"{base}/{rec_id}", json={"status": "reviewed"}, headers=headers)
    assert response.status_code == 422
    assert "terminal state" in response.json()["detail"]

    # implemented cannot be patched to outcome_measured — that would claim a
    # measurement without one.
    other = make_recommendation(ws, title="Second")
    for status in ("reviewed", "accepted", "implemented"):
        patch(client, headers, f"{base}/{other}", {"status": status})
    response = client.patch(f"{base}/{other}", json={"status": "outcome_measured"}, headers=headers)
    assert response.status_code == 422
    assert "recording an outcome" in response.json()["detail"]


def test_outcomes_require_implementation_and_paired_metrics(
    client: TestClient,
) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    base = f"/api/v1/workspaces/{ws}/decisions/recommendations"

    early = make_recommendation(ws, title="Too early")
    response = client.post(
        f"{base}/{early}/outcomes", json={"was_useful": True}, headers=headers
    )
    assert response.status_code == 422
    assert "once the recommendation is implemented" in response.json()["detail"]

    rec_id = make_recommendation(ws, title="Ready")
    for status in ("reviewed", "accepted", "implemented"):
        patch(client, headers, f"{base}/{rec_id}", {"status": status})

    response = client.post(
        f"{base}/{rec_id}/outcomes",
        json={"metric_before": 10},
        headers=headers,
    )
    assert response.status_code == 422
    assert "together" in response.json()["detail"]

    # An honest "not rated yet": was_useful stays null, no fake numbers.
    response = client.post(
        f"{base}/{rec_id}/outcomes",
        json={"was_useful": None, "notes": "Not rated yet"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    outcome = response.json()["outcomes"][0]
    assert outcome["was_useful"] is None
    assert outcome["delta"] is None
    assert response.json()["status"] == "outcome_measured"


def test_summary_reports_outcome_math_honestly(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    base = f"/api/v1/workspaces/{ws}/decisions/recommendations"

    measured = make_recommendation(ws, title="Measured")
    for status in ("reviewed", "accepted", "implemented"):
        patch(client, headers, f"{base}/{measured}", {"status": status})
    client.post(
        f"{base}/{measured}/outcomes",
        json={
            "was_useful": True,
            "metric_name": "revenue",
            "metric_before": 100,
            "metric_after": 150,
        },
        headers=headers,
    )

    make_recommendation(ws, title="Rejected", status=RecommendationStatus.REJECTED)
    unrated = make_recommendation(ws, title="Unrated", status=RecommendationStatus.IMPLEMENTED)
    client.post(
        f"{base}/{unrated}/outcomes",
        json={"was_useful": None, "notes": "No baseline captured"},
        headers=headers,
    )

    summary = get(client, headers, f"/api/v1/workspaces/{ws}/decisions/summary")
    assert summary["total"] == 3
    assert summary["statuses"] == {
        "detected": 0,
        "reviewed": 0,
        "accepted": 0,
        "rejected": 1,
        "implemented": 0,
        "outcome_measured": 2,
    }
    assert summary["priorities"] == {"low": 0, "medium": 3, "high": 0, "critical": 0}
    assert summary["outcomes_recorded"] == 2
    # The unrated outcome is excluded from the denominator, never counted useful.
    assert summary["rated"] == 1
    assert summary["useful"] == 1
    assert summary["usefulness_rate"] == 1.0
    assert summary["avg_metric_delta"] == 50  # (150 - 100) / 1
    assert "unrated outcomes are excluded" in summary["note"]


def test_list_filters_by_status_and_priority(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    strict = make_recommendation(
        ws,
        title="Critical",
        status=RecommendationStatus.REJECTED,
        priority=Priority.CRITICAL,
    )
    make_recommendation(ws, title="Normal")

    listed = get(client, headers, f"/api/v1/workspaces/{ws}/decisions/recommendations")
    assert listed["total"] == 2
    assert listed["statuses"] == {
        "detected": 1,
        "reviewed": 0,
        "accepted": 0,
        "rejected": 1,
        "implemented": 0,
        "outcome_measured": 0,
    }
    assert listed["priorities"] == {"low": 0, "medium": 1, "high": 0, "critical": 1}
    assert [item["title"] for item in listed["items"]] == ["Normal", "Critical"]

    filtered = get(
        client, headers, f"/api/v1/workspaces/{ws}/decisions/recommendations?status=rejected"
    )
    assert filtered["total"] == 1
    assert filtered["items"][0]["id"] == strict

    filtered = get(
        client, headers, f"/api/v1/workspaces/{ws}/decisions/recommendations?priority=critical"
    )
    assert filtered["total"] == 1
    assert filtered["items"][0]["title"] == "Critical"
    # Counts stay workspace-wide so the filter chips never lie.
    assert filtered["statuses"]["rejected"] == 1

    response = client.get(
        f"/api/v1/workspaces/{ws}/decisions/recommendations?status=nope", headers=headers
    )
    assert response.status_code == 422
    assert "Unknown status" in response.json()["detail"]
    response = client.get(
        f"/api/v1/workspaces/{ws}/decisions/recommendations?priority=nope", headers=headers
    )
    assert response.status_code == 422
    assert "Unknown priority" in response.json()["detail"]


def test_foreign_and_unknown_ids_return_404(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws_a = create_workspace(client, headers, name="Alpha")["id"]
    ws_b = create_workspace(client, headers, name="Beta")["id"]
    rec_id = make_recommendation(ws_a, title="Only in Alpha")

    url = f"/api/v1/workspaces/{ws_b}/decisions/recommendations/{rec_id}"
    assert client.get(url, headers=headers).status_code == 404
    assert client.patch(url, json={"status": "reviewed"}, headers=headers).status_code == 404
    assert (
        client.post(f"{url}/outcomes", json={"was_useful": True}, headers=headers).status_code
        == 404
    )
    unknown = f"/api/v1/workspaces/{ws_a}/decisions/recommendations/999999"
    assert client.get(unknown, headers=headers).status_code == 404


def test_decisions_authorisation_matrix(client: TestClient) -> None:
    owner = register(client, "owner@example.com")
    ws = create_workspace(client, owner)["id"]
    rec_id = make_recommendation(ws)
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
    base = f"/api/v1/workspaces/{ws}/decisions"

    # Reads: viewer in, outsider out (404), anonymous 401.
    assert client.get(f"{base}/recommendations", headers=viewer).status_code == 200
    assert client.get(f"{base}/summary", headers=viewer).status_code == 200
    assert (
        client.get(f"{base}/recommendations/{rec_id}", headers=viewer).status_code == 200
    )
    assert client.get(f"{base}/recommendations", headers=outsider).status_code == 404
    assert client.get(f"{base}/recommendations").status_code == 401

    # Writes need data:write — viewers get 403, not a silent save.
    assert client.post(f"{base}/scan", headers=viewer).status_code == 403
    assert (
        client.patch(
            f"{base}/recommendations/{rec_id}", json={"status": "reviewed"}, headers=viewer
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"{base}/recommendations/{rec_id}/outcomes",
            json={"was_useful": True},
            headers=viewer,
        ).status_code
        == 403
    )
    assert client.post(f"{base}/scan", headers=outsider).status_code == 404
    assert client.post(f"{base}/scan").status_code == 401
