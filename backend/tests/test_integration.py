"""Cross-module integration: one workspace's rows flow through every layer.

Phase 11 wires the phases together — the same stored orders must be readable
by the shared analytics engine, turn into a Decision Intelligence finding,
link from a Product Management backlog item as resolved evidence, and close
the loop with a measured outcome that the summary reports honestly.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import create_workspace, register
from tests.test_decisions_api import seed_daily


def test_decline_flows_from_orders_to_analytics_decisions_studio_and_outcome(
    client: TestClient,
) -> None:
    headers = register(client, "flow@example.com")
    ws = create_workspace(client, headers)["id"]
    # 100/day for 10 days, then 50/day: a -50 % decline in the second window.
    seed_daily(ws, [100] * 10 + [50] * 10)
    query = "?from=2026-01-11&to=2026-01-20"

    # 1. The shared analytics engine reads the same rows (Phase 3).
    series = client.get(
        f"/api/v1/workspaces/{ws}/metrics/revenue/series{query}", headers=headers
    )
    assert series.status_code == 200, series.text
    assert series.json()["points"], "the engine must return the seeded revenue"
    scorecard = client.get(f"/api/v1/workspaces/{ws}/scorecard{query}", headers=headers)
    assert scorecard.status_code == 200, scorecard.text
    catalog = client.get(f"/api/v1/workspaces/{ws}/metrics", headers=headers)
    assert any(
        metric["key"] == "revenue" for metric in catalog.json()["metrics"]
    ), "the registry is the single KPI source of truth"

    # 2. The rule engine turns those rows into one recommendation (Phase 10).
    scan = client.post(f"/api/v1/workspaces/{ws}/decisions/scan{query}", headers=headers)
    assert scan.status_code == 200, scan.text
    created = scan.json()["created"]
    assert len(created) == 1
    rec = created[0]
    assert rec["evidence"]["rule"] == "revenue_decline"
    assert rec["supporting_metrics"][0]["change"] == -0.5
    rec_id = rec["id"]

    # 3. The backlog links to that recommendation and resolves the evidence
    #    (Phase 9 interop with Phase 10 rows).
    feature = client.post(
        f"/api/v1/workspaces/{ws}/backlog",
        json={
            "title": "Win back the lapsed repeat buyers",
            "source": "decision",
            "evidence_ref": str(rec_id),
            "reach": 500,
            "impact": 2,
            "confidence": 0.8,
            "effort": 3,
        },
        headers=headers,
    )
    assert feature.status_code == 201, feature.text
    evidence = feature.json()["evidence"]
    assert evidence["resolved"] is True
    assert evidence["label"] == f"Recommendation: {rec['title']}"
    assert feature.json()["rice"]["score"] == 266.6667  # (500*2*0.8)/3

    # The list endpoint resolves it too, from the shared cache.
    backlog = client.get(f"/api/v1/workspaces/{ws}/backlog", headers=headers).json()
    linked = next(item for item in backlog["items"] if item["id"] == feature.json()["id"])
    assert linked["evidence"]["resolved"] is True

    # 4. Walk the lifecycle and record the outcome (Phase 10).
    base = f"/api/v1/workspaces/{ws}/decisions/recommendations/{rec_id}"
    for status in ("reviewed", "accepted", "implemented"):
        moved = client.patch(base, json={"status": status}, headers=headers)
        assert moved.status_code == 200, moved.text
    outcome = client.post(
        f"{base}/outcomes",
        json={
            "was_useful": True,
            "metric_name": "revenue",
            "metric_before": 500,
            "metric_after": 750,
            "notes": "Repeat-buyer win-back campaign launched",
        },
        headers=headers,
    )
    assert outcome.status_code == 201, outcome.text
    assert outcome.json()["status"] == "outcome_measured"
    assert outcome.json()["outcomes"][0]["delta"] == 250

    # 5. The summary closes the loop with math that matches the input.
    summary = client.get(f"/api/v1/workspaces/{ws}/decisions/summary", headers=headers)
    assert summary.status_code == 200
    stats = summary.json()
    assert stats["total"] == 1
    assert stats["statuses"]["outcome_measured"] == 1
    assert stats["usefulness_rate"] == 1.0
    assert stats["avg_metric_delta"] == 250

    # 6. An open rule would be skipped; a *measured* one may fire again with
    #    fresh evidence (ADR-024) — total grows, but nothing was duplicated
    #    while the recommendation was still open.
    rescan = client.post(f"/api/v1/workspaces/{ws}/decisions/scan{query}", headers=headers)
    assert rescan.status_code == 200
    assert rescan.json()["created_count"] == 1
    listed = client.get(
        f"/api/v1/workspaces/{ws}/decisions/recommendations", headers=headers
    ).json()
    assert listed["total"] == 2  # the measured finding + its fresh re-fire


def test_modules_stay_isolated_between_workspaces(client: TestClient) -> None:
    """Integration never leaks: workspace B cannot read A's chain."""
    owner = register(client, "iso-owner@example.com")
    ws_a = create_workspace(client, owner, name="Alpha")["id"]
    seed_daily(ws_a, [100] * 10 + [50] * 10)
    scan = client.post(
        f"/api/v1/workspaces/{ws_a}/decisions/scan?from=2026-01-11&to=2026-01-20",
        headers=owner,
    )
    rec_id = scan.json()["created"][0]["id"]

    other = register(client, "iso-other@example.com")
    ws_b = create_workspace(client, other, name="Beta")["id"]

    # Foreign ids are 404 everywhere, never a 403 that confirms existence.
    assert (
        client.get(
            f"/api/v1/workspaces/{ws_b}/decisions/recommendations/{rec_id}",
            headers=other,
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/workspaces/{ws_b}/backlog",
            json={"title": "Sneaky", "source": "decision", "evidence_ref": str(rec_id)},
            headers=other,
        ).status_code
        == 201
    )  # created, but evidence must NOT resolve across workspaces
    backlog = client.get(f"/api/v1/workspaces/{ws_b}/backlog", headers=other).json()
    assert backlog["items"][0]["evidence"]["resolved"] is False
