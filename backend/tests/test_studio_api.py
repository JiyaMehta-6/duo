"""Product Management Studio API: backlog, RICE, roadmap, releases, experiments (Phase 9).

Every expected number is derived by hand from the documented formulas
(ADR-023): the RICE score, the median-split quadrants, adoption from seeded
`feature_events`, and lift/p-values from the two-proportion z-test.
"""

from __future__ import annotations

from datetime import date, datetime

from fastapi.testclient import TestClient

from app.db.session import SessionLocal
from app.models.decisions import Recommendation
from app.models.events import Feature, FeatureEvent
from app.services.scoring import (
    InvalidScore,
    quadrant,
    rice,
    two_proportion_z_test,
)
from tests.conftest import create_workspace, register

RANGE = "from=2026-01-01&to=2026-03-31"


def get(client: TestClient, headers: dict[str, str], url: str):
    response = client.get(url, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def post(client: TestClient, headers: dict[str, str], url: str, body: dict | None = None):
    response = client.post(url, json=body if body is not None else {}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def make_feature(client: TestClient, headers: dict[str, str], ws: int, **overrides) -> dict:
    body = {"title": "Feature", **overrides}
    return post(client, headers, f"/api/v1/workspaces/{ws}/backlog", body)


# --------------------------------------------------------------------------- #
# The scoring service (unit level)
# --------------------------------------------------------------------------- #


def test_rice_matches_the_formula_and_refuses_impossible_inputs() -> None:
    assert rice(1000, 2, 0.8, 2) == 800.0  # (1000 * 2 * 0.8) / 2
    assert rice(500, 1, 0.5, 3) == 83.3333  # 250 / 3, rounded to 4 dp
    for kwargs in (
        {"reach": -1, "impact": 1, "confidence": 0.5, "effort": 1},
        {"reach": 10, "impact": 0, "confidence": 0.5, "effort": 1},
        {"reach": 10, "impact": 1, "confidence": 0, "effort": 1},
        {"reach": 10, "impact": 1, "confidence": 1.5, "effort": 1},
        {"reach": 10, "impact": 1, "confidence": 0.5, "effort": 0},
    ):
        try:
            rice(**kwargs)
        except InvalidScore as exc:
            assert "must be" in str(exc)
        else:  # pragma: no cover - the refusal is the contract
            raise AssertionError(f"rice() accepted {kwargs}")


def test_z_test_computes_lift_and_refuses_empty_arms() -> None:
    lift, p_value, significant = two_proportion_z_test(0.2, 1000, 0.3, 1000)
    assert lift == 0.1
    assert p_value is not None and p_value < 0.001
    assert significant is True
    # Identical rates: z = 0 → p = 1.0, never "significant".
    lift, p_value, significant = two_proportion_z_test(0.5, 100, 0.5, 100)
    assert (lift, p_value, significant) == (0.0, 1.0, False)
    # No sample in one arm: p-value stays undefined (ADR-004).
    lift, p_value, significant = two_proportion_z_test(0.5, 100, 0.4, 0)
    assert p_value is None and significant is False
    assert lift == -0.1


def test_quadrants_split_at_the_given_medians() -> None:
    assert quadrant(effort=1, impact=3, median_effort=5, median_impact=2) == "quick_win"
    assert quadrant(effort=9, impact=3, median_effort=5, median_impact=2) == "big_bet"
    assert quadrant(effort=3, impact=1, median_effort=5, median_impact=2) == "fill_in"
    assert quadrant(effort=9, impact=1, median_effort=5, median_impact=2) == "time_sink"


# --------------------------------------------------------------------------- #
# Backlog
# --------------------------------------------------------------------------- #


def test_backlog_computes_rice_server_side(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    created = make_feature(
        client, headers, ws, title="Export centre", reach=1000, impact=2,
        confidence=0.8, effort=2,
    )
    assert created["rice"]["score"] == 800.0
    assert created["rice"]["formula"] == "(reach x impact x confidence) / effort"
    assert created["rice"]["reach"] == 1000
    assert created["stage"] == "idea"
    assert created["stories"] == []
    assert created["evidence"]["source"] == "manual"
    assert "assumption" in created["evidence"]["note"]

    listed = get(client, headers, f"/api/v1/workspaces/{ws}/backlog")
    assert listed["total"] == 1
    assert listed["stages"]["idea"] == 1
    assert [item["rice"]["score"] for item in listed["items"]] == [800.0]
    # Highest RICE first: a cheaper feature outranks a bigger one.
    make_feature(client, headers, ws, title="Quick win", reach=1000, impact=1,
                 confidence=1.0, effort=1)
    listed = get(client, headers, f"/api/v1/workspaces/{ws}/backlog")
    assert [item["title"] for item in listed["items"]] == ["Quick win", "Export centre"]


def test_backlog_refuses_impossible_rice_inputs(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    response = client.post(
        f"/api/v1/workspaces/{ws}/backlog",
        json={"title": "No effort", "effort": 0},
        headers=headers,
    )
    assert response.status_code == 422
    assert "effort must be > 0" in response.json()["detail"]
    response = client.post(
        f"/api/v1/workspaces/{ws}/backlog",
        json={"title": "Sure thing", "confidence": 1.5},
        headers=headers,
    )
    assert response.status_code == 422


def test_patch_recomputes_score_and_stamps_the_release_date(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    feature = make_feature(client, headers, ws, title="Ship it", reach=100, impact=1,
                           confidence=0.5, effort=1)
    assert feature["rice"]["score"] == 50.0

    response = client.patch(
        f"/api/v1/workspaces/{ws}/backlog/{feature['id']}",
        json={"effort": 4},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["rice"]["score"] == 12.5  # 50 / 4 recomputed

    response = client.patch(
        f"/api/v1/workspaces/{ws}/backlog/{feature['id']}",
        json={"stage": "released"},
        headers=headers,
    )
    body = response.json()
    assert body["stage"] == "released"
    assert body["released_on"] == date.today().isoformat()


def test_evidence_is_resolved_or_plainly_an_assumption(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]

    manual = make_feature(client, headers, ws, title="Gut feel", source="manual")
    assert manual["evidence"]["resolved"] is False
    assert "assumption" in manual["evidence"]["note"]

    good = make_feature(
        client, headers, ws, title="Churn spike", source="analytics", evidence_ref="revenue"
    )
    assert good["evidence"]["resolved"] is True
    assert "Revenue" in good["evidence"]["label"]

    bogus = make_feature(
        client, headers, ws, title="Made up", source="analytics", evidence_ref="not_a_metric"
    )
    assert bogus["evidence"]["resolved"] is False
    assert "not_a_metric" in bogus["evidence"]["note"]

    db = SessionLocal()
    try:
        tracked = Feature(workspace_id=ws, key="dashboards", name="Dashboards")
        recommendation = Recommendation(
            workspace_id=ws, title="Fix onboarding drop-off", source_module="rules"
        )
        db.add_all([tracked, recommendation])
        db.commit()
        decision_ref = recommendation.id
    finally:
        db.close()

    market = make_feature(
        client, headers, ws, title="Dashboards parity", source="market", evidence_ref="dashboards"
    )
    assert market["evidence"]["resolved"] is True
    assert "Dashboards" in market["evidence"]["label"]

    decision = make_feature(
        client, headers, ws, title="Act on rec", source="decision", evidence_ref=str(decision_ref)
    )
    assert decision["evidence"]["resolved"] is True
    assert "onboarding" in decision["evidence"]["label"]

    unresolved = make_feature(
        client, headers, ws, title="Ghost rec", source="decision", evidence_ref="999999"
    )
    assert unresolved["evidence"]["resolved"] is False


# --------------------------------------------------------------------------- #
# User stories
# --------------------------------------------------------------------------- #


def test_stories_carry_acceptance_criteria(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    feature = make_feature(client, headers, ws, title="Export centre")

    story = post(
        client, headers, f"/api/v1/workspaces/{ws}/backlog/{feature['id']}/stories",
        {
            "title": "Download CSV",
            "description": "As an analyst I want to download the report",
            "acceptance_criteria": ["  Given a report, when I click export, then a CSV downloads",
 "CSV columns match the visible table"],
        },
    )
    assert story["status"] == "todo"
    assert story["acceptance_criteria"] == [
        "Given a report, when I click export, then a CSV downloads",
        "CSV columns match the visible table",
    ]

    listed = get(client, headers, f"/api/v1/workspaces/{ws}/backlog")
    assert len(listed["items"][0]["stories"]) == 1

    blank = client.post(
        f"/api/v1/workspaces/{ws}/backlog/{feature['id']}/stories",
        json={"title": "Empty", "acceptance_criteria": ["   "]},
        headers=headers,
    )
    assert blank.status_code == 422
    none = client.post(
        f"/api/v1/workspaces/{ws}/backlog/{feature['id']}/stories",
        json={"title": "Empty", "acceptance_criteria": []},
        headers=headers,
    )
    assert none.status_code == 422

    done = client.patch(
        f"/api/v1/workspaces/{ws}/stories/{story['id']}",
        json={"status": "done"},
        headers=headers,
    )
    assert done.status_code == 200 and done.json()["status"] == "done"

    bad = client.patch(
        f"/api/v1/workspaces/{ws}/stories/{story['id']}",
        json={"acceptance_criteria": [" "]},
        headers=headers,
    )
    assert bad.status_code == 422
    missing = client.patch(
        f"/api/v1/workspaces/{ws}/stories/999999", json={"status": "done"}, headers=headers
    )
    assert missing.status_code == 404


# --------------------------------------------------------------------------- #
# Roadmap + matrix
# --------------------------------------------------------------------------- #


def test_roadmap_groups_features_and_reports_unassigned(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    milestone = post(
        client, headers, f"/api/v1/workspaces/{ws}/roadmap",
        {"name": "Q1 2026", "description": "First quarter", "target_date": "2026-03-31"},
    )
    assert milestone["feature_count"] == 0

    assigned = make_feature(client, headers, ws, title="In Q1", reach=100, impact=2,
                            confidence=0.5, effort=1, roadmap_id=milestone["id"])
    assert assigned["roadmap_name"] == "Q1 2026"
    make_feature(client, headers, ws, title="Unassigned", reach=10, impact=1,
                 confidence=0.5, effort=1)

    listed = get(client, headers, f"/api/v1/workspaces/{ws}/roadmap")
    assert listed["unassigned_features"] == 1
    (q1,) = listed["milestones"]
    assert q1["feature_count"] == 1
    assert q1["total_rice"] == 100.0  # (100 * 2 * 0.5) / 1
    assert q1["features"][0]["title"] == "In Q1"
    assert q1["target_date"] == "2026-03-31"

    updated = client.patch(
        f"/api/v1/workspaces/{ws}/roadmap/{milestone['id']}",
        json={"status": "active"},
        headers=headers,
    )
    assert updated.json()["status"] == "active"

    foreign = client.post(
        f"/api/v1/workspaces/{ws}/backlog",
        json={"title": "Bad link", "roadmap_id": 999999},
        headers=headers,
    )
    assert foreign.status_code == 404


def test_impact_effort_matrix_splits_at_the_medians(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed = [
        ("A", 1, 3), ("B", 3, 2), ("C", 7, 3), ("D", 10, 1), ("E", 9, 3),
    ]
    for title, effort, impact in seed:
        make_feature(client, headers, ws, title=title, reach=100, impact=impact,
                     confidence=1.0, effort=effort)

    matrix = get(client, headers, f"/api/v1/workspaces/{ws}/rice-matrix")
    # efforts [1,3,7,9,10] → median 7; impacts [1,2,3,3,3] → median 3.
    assert (matrix["median_effort"], matrix["median_impact"]) == (7, 3)
    quadrants = {point["title"]: point["quadrant"] for point in matrix["points"]}
    assert quadrants == {
        "A": "quick_win", "B": "fill_in", "C": "quick_win",
        "D": "time_sink", "E": "big_bet",
    }
    assert "median" in matrix["note"]


def test_empty_backlog_matrix_is_an_honest_empty_state(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    matrix = get(client, headers, f"/api/v1/workspaces/{ws}/rice-matrix")
    assert matrix["points"] == []
    assert "No backlog items yet" in matrix["note"]


# --------------------------------------------------------------------------- #
# Release tracking
# --------------------------------------------------------------------------- #


def test_releases_measure_post_release_usage(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    tracked = make_feature(
        client, headers, ws, title="Dashboards", stage="released",
        feature_key="dashboards", released_on="2026-01-01",
    )
    make_feature(client, headers, ws, title="Untracked ship", stage="released")

    db = SessionLocal()
    try:
        from app.models.commerce import Customer

        buyers = [
            Customer(workspace_id=ws, email=f"buyer{i}@example.com",
                     acquisition_date=date(2026, 1, 1))
            for i in (1, 2)
        ]
        db.add_all(buyers)
        db.flush()
        feature = Feature(workspace_id=ws, key="dashboards", name="Dashboards")
        db.add(feature)
        db.flush()
        db.add_all(
            [
                FeatureEvent(workspace_id=ws, feature_id=feature.id,
                             customer_id=buyers[0].id,
                             occurred_at=datetime(2026, 1, 15, 9), usage_count=3),
                FeatureEvent(workspace_id=ws, feature_id=feature.id,
                             customer_id=buyers[1].id,
                             occurred_at=datetime(2026, 2, 2, 9), usage_count=2),
            ]
        )
        db.commit()
    finally:
        db.close()

    listed = get(client, headers, f"/api/v1/workspaces/{ws}/releases?{RANGE}")
    assert listed["range"] == {"from": "2026-01-01", "to": "2026-03-31"}
    dashboards, untracked = listed["releases"]  # tracked releases first
    assert untracked["usage"] is None
    assert "Not tracked" in untracked["note"]
    assert dashboards["feature_request_id"] == tracked["id"]
    usage = dashboards["usage"]
    assert usage["users"] == 2
    assert usage["usage"] == 5
    # adoption = distinct users ÷ customers in the workspace (2 seeded).
    assert usage["adoption_rate"] == 1.0
    assert usage["window_from"] == "2026-01-01"
    assert "feature_events" in listed["note"] or "Adoption" in listed["note"]


# --------------------------------------------------------------------------- #
# Experiments
# --------------------------------------------------------------------------- #


def test_experiment_stats_are_computed_locally(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    exp = post(
        client, headers, f"/api/v1/workspaces/{ws}/experiments",
        {
            "name": "New checkout button",
            "hypothesis": "A green button converts better",
            "primary_metric": "conversion",
            "variants": [
                {"variant": "control", "sample_size": 1000, "conversion_rate": 0.2},
                {"variant": "green", "sample_size": 1000, "conversion_rate": 0.3},
            ],
        },
    )
    assert exp["status"] == "draft"  # no started_on yet
    control, green = exp["results"]
    assert (control["lift"], control["p_value"], control["is_significant"]) == (0.0, None, False)
    assert green["lift"] == 0.1
    assert green["p_value"] is not None and green["p_value"] < 0.001
    assert green["is_significant"] is True
    assert "two-proportion z-test" in exp["note"]

    # A third arm with no sample keeps an undefined p-value.
    extra = client.post(
        f"/api/v1/workspaces/{ws}/experiments/{exp['id']}/results",
        json={"variant": "blue", "sample_size": 0, "conversion_rate": 0.5},
        headers=headers,
    )
    assert extra.status_code == 201
    blue = next(r for r in extra.json()["results"] if r["variant"] == "blue")
    assert blue["p_value"] is None
    assert blue["is_significant"] is False
    assert extra.json()["status"] == "running"  # recording a result starts it

    dupes = client.post(
        f"/api/v1/workspaces/{ws}/experiments",
        json={
            "name": "Dupes",
            "variants": [
                {"variant": "a", "sample_size": 10, "conversion_rate": 0.1},
                {"variant": "a", "sample_size": 10, "conversion_rate": 0.2},
            ],
        },
        headers=headers,
    )
    assert dupes.status_code == 422
    one = client.post(
        f"/api/v1/workspaces/{ws}/experiments",
        json={"name": "One", "variants": [{"variant": "a", "sample_size": 1, "conversion_rate": 0.1}]},
        headers=headers,
    )
    assert one.status_code == 422


def test_updating_the_control_recomputes_every_arm(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    exp = post(
        client, headers, f"/api/v1/workspaces/{ws}/experiments",
        {
            "name": "Recomputed",
            "variants": [
                {"variant": "control", "sample_size": 100, "conversion_rate": 0.2},
                {"variant": "test", "sample_size": 100, "conversion_rate": 0.3},
            ],
        },
    )
    assert exp["results"][1]["lift"] == 0.1

    # Control was undercounted: with rate 0.4 the variant now *underperforms*.
    updated = client.post(
        f"/api/v1/workspaces/{ws}/experiments/{exp['id']}/results",
        json={"variant": "control", "sample_size": 100, "conversion_rate": 0.4},
        headers=headers,
    )
    assert updated.status_code == 201
    control, test_arm = updated.json()["results"]
    assert control["p_value"] is None
    assert test_arm["lift"] == -0.1  # 0.3 - 0.4 recomputed against the new control
    # z ≈ 1.48, p ≈ 0.14 → not significant at n=100 per arm.
    assert test_arm["is_significant"] is False

    missing = client.post(
        f"/api/v1/workspaces/{ws}/experiments/999999/results",
        json={"variant": "x", "sample_size": 10, "conversion_rate": 0.1},
        headers=headers,
    )
    assert missing.status_code == 404


# --------------------------------------------------------------------------- #
# Authorisation
# --------------------------------------------------------------------------- #


def test_studio_authorisation_matrix(client: TestClient) -> None:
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
    payload = {"title": "Needs write"}

    # Reads: viewer in, outsider out (404), anonymous 401.
    assert client.get(f"/api/v1/workspaces/{ws}/backlog", headers=viewer).status_code == 200
    assert client.get(f"/api/v1/workspaces/{ws}/backlog", headers=outsider).status_code == 404
    assert client.get(f"/api/v1/workspaces/{ws}/backlog").status_code == 401
    # Writes need data:write — viewers get 403, not a silent save.
    assert (
        client.post(f"/api/v1/workspaces/{ws}/backlog", json=payload, headers=viewer).status_code
        == 403
    )
    assert (
        client.post(f"/api/v1/workspaces/{ws}/backlog", json=payload, headers=outsider).status_code
        == 404
    )
    assert client.post(f"/api/v1/workspaces/{ws}/backlog", json=payload).status_code == 401
    assert (
        client.post(f"/api/v1/workspaces/{ws}/roadmap", json={"name": "X"}, headers=viewer).status_code
        == 403
    )


def test_foreign_ids_return_404_not_403(client: TestClient) -> None:
    owner = register(client, "owner@example.com")
    ws_a = create_workspace(client, owner, name="Alpha")["id"]
    ws_b = create_workspace(client, owner, name="Beta", model="b2b")["id"]
    feature = make_feature(client, owner, ws_a, title="Only in A")

    assert (
        client.get(f"/api/v1/workspaces/{ws_b}/backlog/{feature['id']}", headers=owner).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/workspaces/{ws_b}/backlog/{feature['id']}",
            json={"title": "stolen"},
            headers=owner,
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/workspaces/{ws_b}/backlog/{feature['id']}/stories",
            json={"title": "s", "acceptance_criteria": ["x"]},
            headers=owner,
        ).status_code
        == 404
    )
