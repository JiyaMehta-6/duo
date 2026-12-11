"""Predictive Intelligence API: forecast, anomalies, churn, registry (Phase 8).

Every expected number here is derived by hand from the documented formulas
(ADR-022): the OLS trend on a perfectly linear revenue series, the modified
z-score on a hand-built series, and the weighted churn score on two buyers
with known order histories.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal as D

from fastapi.testclient import TestClient

from app.db.session import SessionLocal
from app.models.commerce import Customer, Transaction, TransactionStatus
from app.services.predictive import (
    InsufficientData,
    churn_risk,
    detect_anomalies,
    fit_forecast,
)
from tests.conftest import create_workspace, register

SPAN = "from=2026-01-01&to=2026-01-10"


def get(client: TestClient, headers: dict[str, str], url: str):
    response = client.get(url, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def seed_revenue(workspace_id: int, values: list[float]) -> None:
    """One paid order per consecutive day from 2026-01-01, revenue = value."""
    db = SessionLocal()
    try:
        customer = Customer(
            workspace_id=workspace_id,
            email="buyer@example.com",
            acquisition_date=date(2026, 1, 1),
        )
        db.add(customer)
        db.flush()
        for index, value in enumerate(values):
            db.add(
                Transaction(
                    workspace_id=workspace_id,
                    order_number=f"SO-{index}",
                    customer_id=customer.id,
                    ordered_at=datetime(2026, 1, 1 + index, 9, 0),
                    status=TransactionStatus.PAID,
                    total=D(str(value)),
                    tax=D("0.00"),
                )
            )
        db.commit()
    finally:
        db.close()


def seed_buyers(workspace_id: int) -> None:
    """Two buyers: one order on day 1 of the range, two orders on the last
    two days (range = Jan 1 … Mar 31 2026, 90 days)."""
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
                    order_number=f"SO-C{index}",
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


# --------------------------------------------------------------------------- #
# The estimators (unit level)
# --------------------------------------------------------------------------- #


def test_forecast_fits_a_perfect_line_with_zero_holdout_error() -> None:
    result = fit_forecast([10, 20, 30, 40, 50, 60, 70, 80, 90, 100])
    # y = 10·x + 10 exactly, so the holdout sees no error at all.
    assert result.metrics == {"mae": 0.0, "rmse": 0.0, "mape": 0.0}
    assert (result.train_rows, result.test_rows) == (8, 2)  # last 20 % held out
    assert result.slope == 10.0
    assert result.sigma == 0.0
    assert result.limitations["small_dataset"] is True  # 10 < 12 periods


def test_forecast_refuses_series_that_are_too_short() -> None:
    try:
        fit_forecast([1.0, 2.0, 3.0, 4.0, 5.0])
    except InsufficientData as exc:
        assert "at least 6 periods" in str(exc)
    else:  # pragma: no cover - the refusal is the contract
        raise AssertionError("a 5-point series must be refused")


def test_modified_z_scores_flag_the_spike_and_survive_a_flat_series() -> None:
    values = [10, 10, 10, 10, 20, 20, 20, 20, 20, 100]
    z_scores, flags, median, mad = detect_anomalies(values)
    assert (median, mad) == (20.0, 5.0)
    # 0.6745 · (100 − 20) / 5 = 10.792 → flagged; 10s sit at −1.349.
    assert z_scores[-1] == 10.792
    assert flags == [False, False, False, False, False, False, False, False, False, True]
    # A constant series has MAD = 0: deviations are flagged with a null score.
    flat_z, flat_flags, flat_median, flat_mad = detect_anomalies([7.0, 7.0, 7.0])
    assert (flat_median, flat_mad) == (7.0, 0.0)
    assert flat_z == [0.0, 0.0, 0.0]
    assert flat_flags == [False, False, False]


def test_churn_risk_is_the_documented_weighted_score() -> None:
    # One order 89 days ago: recency 89/90, frequency 1 − 1/5, no cadence.
    stale = churn_risk(89, 1, None)
    assert stale["risk"] == 0.7344  # 0.5·0.9889 + 0.3·0.8 + 0.2·0
    assert stale["label"] == "high"
    # Ordered yesterday and the day before: recency 0, frequency 0.6,
    # cadence 1/60.
    fresh = churn_risk(0, 2, 1.0)
    assert fresh["risk"] == 0.1833  # 0.5·0 + 0.3·0.6 + 0.2·0.0167
    assert fresh["label"] == "low"
    assert fresh["components"] == {"recency": 0.0, "frequency": 0.6, "cadence": 0.0167}


# --------------------------------------------------------------------------- #
# Forecast endpoint
# --------------------------------------------------------------------------- #


def test_forecast_reports_history_projection_and_holdout_error(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_revenue(ws, [10, 20, 30, 40, 50, 60, 70, 80, 90, 100])

    data = get(
        client,
        headers,
        f"/api/v1/workspaces/{ws}/forecast?{SPAN}&horizon=5",
    )
    assert data["metric"]["key"] == "revenue"
    assert data["granularity"] == "day"
    assert len(data["history"]) == 10
    assert data["history"][0] == {"period": "2026-01-01", "value": 10.0}
    # The line continues: 110, 120, … with a zero-width interval (sigma = 0).
    assert [point["value"] for point in data["forecast"]] == [110.0, 120.0, 130.0, 140.0, 150.0]
    assert data["forecast"][0]["lower"] == 110.0
    assert data["forecast"][0]["upper"] == 110.0
    assert data["forecast"][0]["period"] == "2026-01-11"
    assert data["fit"] == {"mae": 0.0, "rmse": 0.0, "mape": 0.0}
    assert (data["train_rows"], data["test_rows"]) == (8, 2)
    assert "Trained on 8 periods" in data["limitations"]["note"]


def test_forecast_refuses_a_range_that_is_too_small(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_revenue(ws, [10, 20, 30, 40, 50])

    response = client.get(
        f"/api/v1/workspaces/{ws}/forecast?from=2026-01-01&to=2026-01-05",
        headers=headers,
    )
    assert response.status_code == 422
    assert "at least 6 periods" in response.json()["detail"]


def test_forecast_metric_must_belong_to_the_business_model(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]  # default b2c
    assert (
        client.get(
            f"/api/v1/workspaces/{ws}/forecast?metric=mrr&{SPAN}",
            headers=headers,
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/workspaces/{ws}/forecast?metric=nope&{SPAN}",
            headers=headers,
        ).status_code
        == 404
    )


# --------------------------------------------------------------------------- #
# Anomaly endpoint
# --------------------------------------------------------------------------- #


def test_anomalies_flag_exactly_the_spike_period(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_revenue(ws, [10, 10, 10, 10, 20, 20, 20, 20, 20, 100])

    data = get(
        client,
        headers,
        f"/api/v1/workspaces/{ws}/anomalies?from=2026-01-01&to=2026-01-10",
    )
    assert (data["median"], data["mad"]) == (20.0, 5.0)
    assert data["threshold"] == 3.5
    assert data["anomalies"] == 1
    flagged = [point for point in data["points"] if point["flagged"]]
    assert len(flagged) == 1
    assert flagged[0]["period"] == "2026-01-10"
    assert flagged[0]["z"] == 10.792


def test_anomalies_refuse_too_few_periods(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_revenue(ws, [10, 20, 30])

    response = client.get(
        f"/api/v1/workspaces/{ws}/anomalies?from=2026-01-01&to=2026-01-03",
        headers=headers,
    )
    assert response.status_code == 422
    assert "at least 6 periods" in response.json()["detail"]


# --------------------------------------------------------------------------- #
# Churn risk endpoint
# --------------------------------------------------------------------------- #


def test_churn_risk_scores_buyers_by_hand(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_buyers(ws)

    data = get(
        client,
        headers,
        f"/api/v1/workspaces/{ws}/churn-risk?from=2026-01-01&to=2026-03-31",
    )
    assert data["customers_scored"] == 2
    assert (data["high"], data["medium"], data["low"]) == (1, 0, 1)

    dormant, active = data["customers"]  # sorted by risk, highest first
    assert dormant["email"] == "dormant@example.com"
    assert dormant["risk"] == 0.7344
    assert dormant["label"] == "high"
    assert dormant["orders"] == 1
    assert dormant["last_order_on"] == "2026-01-01"
    # 100 + (100/90·365)·(1 − 0.7344) = 207.72
    assert dormant["value"] == 100.0
    assert dormant["clv_estimate"] == 207.72

    assert active["risk"] == 0.1833
    assert active["label"] == "low"
    assert active["orders"] == 2
    assert active["components"]["cadence"] == 0.0167
    assert "heuristic" in data["note"]


def test_churn_risk_is_b2c_only(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers, model="b2b")["id"]
    response = client.get(
        f"/api/v1/workspaces/{ws}/churn-risk?{SPAN}",
        headers=headers,
    )
    assert response.status_code == 404
    assert "b2b" in response.json()["detail"]


def test_churn_risk_is_empty_not_broken_without_orders(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    data = get(
        client,
        headers,
        f"/api/v1/workspaces/{ws}/churn-risk?from=2026-01-01&to=2026-03-31",
    )
    assert data["customers_scored"] == 0
    assert data["customers"] == []


# --------------------------------------------------------------------------- #
# Model registry: train, versions, prediction history
# --------------------------------------------------------------------------- #


def test_training_forecast_creates_versioned_runs_and_predictions(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_revenue(ws, [10, 20, 30, 40, 50, 60, 70, 80, 90, 100])

    body = {"from": "2026-01-01", "to": "2026-01-10", "horizon": 5}
    first = client.post(
        f"/api/v1/workspaces/{ws}/models/revenue_forecast/train",
        json=body,
        headers=headers,
    )
    assert first.status_code == 201, first.text
    detail = first.json()
    assert detail["model"]["model_key"] == "revenue_forecast"
    assert detail["model"]["task_type"] == "forecasting"
    (run,) = detail["model"]["runs"]
    assert run["version"] == 1
    assert run["status"] == "succeeded"
    assert run["metrics"] == {"mae": 0.0, "rmse": 0.0, "mape": 0.0}
    assert run["train_rows"] == 8
    assert run["test_rows"] == 2
    assert "holdout" in run["validation_strategy"]
    assert len(detail["predictions"]) == 5
    assert detail["predictions"][0]["entity_type"] == "metric"
    assert detail["predictions"][0]["score"] == 110.0
    assert detail["predictions"][0]["for_date"] == "2026-01-11T00:00:00"
    assert detail["predictions"][0]["output"]["period"] == "2026-01-11"

    # A second run bumps the version and keeps the history.
    second = client.post(
        f"/api/v1/workspaces/{ws}/models/revenue_forecast/train",
        json=body,
        headers=headers,
    )
    assert second.status_code == 201
    versions = [run["version"] for run in second.json()["model"]["runs"]]
    assert sorted(versions) == [1, 2]
    assert second.json()["model"]["runs"][0]["version"] == 2  # newest first

    listed = get(client, headers, f"/api/v1/workspaces/{ws}/models")
    assert [model["model_key"] for model in listed["models"]] == ["revenue_forecast"]

    detail_get = get(client, headers, f"/api/v1/workspaces/{ws}/models/revenue_forecast")
    assert len(detail_get["predictions"]) == 5  # latest run only


def test_training_anomalies_persists_only_flagged_periods(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_revenue(ws, [10, 10, 10, 10, 20, 20, 20, 20, 20, 100])

    response = client.post(
        f"/api/v1/workspaces/{ws}/models/metric_anomaly/train",
        json={"from": "2026-01-01", "to": "2026-01-10"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    detail = response.json()
    (run,) = detail["model"]["runs"]
    assert run["metrics"] == {"anomalies": 1, "points": 10, "threshold": 3.5}
    assert len(detail["predictions"]) == 1
    prediction = detail["predictions"][0]
    assert prediction["entity_type"] == "period"
    assert prediction["score"] == 10.792
    assert prediction["output"]["period"] == "2026-01-10"


def test_training_churn_scores_every_buyer(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_buyers(ws)

    response = client.post(
        f"/api/v1/workspaces/{ws}/models/customer_churn/train",
        json={"from": "2026-01-01", "to": "2026-03-31"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    detail = response.json()
    (run,) = detail["model"]["runs"]
    assert run["metrics"] == {"customers_scored": 2, "high": 1, "medium": 0, "low": 1}
    assert run["limitations"]["no_labels"] is True  # no precision/recall invented
    assert "holdout" not in run["validation_strategy"]
    assert len(detail["predictions"]) == 2
    scores = sorted(prediction["score"] for prediction in detail["predictions"])
    assert scores == [0.1833, 0.7344]


def test_training_refuses_unknown_jobs_small_ranges_and_wrong_models(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers)["id"]
    seed_revenue(ws, [10, 20, 30, 40, 50])

    unknown = client.post(
        f"/api/v1/workspaces/{ws}/models/magic/train", json={}, headers=headers
    )
    assert unknown.status_code == 422
    assert "revenue_forecast" in unknown.json()["detail"]

    too_small = client.post(
        f"/api/v1/workspaces/{ws}/models/revenue_forecast/train",
        json={"from": "2026-01-01", "to": "2026-01-05"},
        headers=headers,
    )
    assert too_small.status_code == 422
    assert "at least 6 periods" in too_small.json()["detail"]

    wrong_metric = client.post(
        f"/api/v1/workspaces/{ws}/models/revenue_forecast/train",
        json={"from": "2026-01-01", "to": "2026-01-10", "metric": "mrr"},
        headers=headers,
    )
    assert wrong_metric.status_code == 404

    # Churn refuses to train in a B2B workspace, and an untrained model 404s.
    b2b = create_workspace(client, headers, name="B2B Co", model="b2b")["id"]
    churn = client.post(
        f"/api/v1/workspaces/{b2b}/models/customer_churn/train", json={}, headers=headers
    )
    assert churn.status_code == 404
    assert (
        client.get(
            f"/api/v1/workspaces/{ws}/models/never_trained", headers=headers
        ).status_code
        == 404
    )


def test_registry_respects_authorisation(client: TestClient) -> None:
    owner = register(client, "owner@example.com")
    ws = create_workspace(client, owner)["id"]
    seed_revenue(ws, [10, 20, 30, 40, 50, 60, 70, 80, 90, 100])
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
    body = {"from": "2026-01-01", "to": "2026-01-10"}

    # Reads: viewer in, outsider out, anonymous 401.
    assert client.get(f"/api/v1/workspaces/{ws}/models", headers=viewer).status_code == 200
    assert client.get(f"/api/v1/workspaces/{ws}/models", headers=outsider).status_code == 404
    assert client.get(f"/api/v1/workspaces/{ws}/models").status_code == 401
    # Training needs data:write — a viewer gets 403, not a silent run.
    assert (
        client.post(
            f"/api/v1/workspaces/{ws}/models/revenue_forecast/train",
            json=body,
            headers=viewer,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/workspaces/{ws}/models/revenue_forecast/train",
            json=body,
            headers=outsider,
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/workspaces/{ws}/models/revenue_forecast/train",
            json=body,
        ).status_code
        == 401
    )
