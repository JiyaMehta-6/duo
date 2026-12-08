"""Phase 0 acceptance tests: service liveness, database readiness, error safety."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_returns_service_info() -> None:
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "DUO API"
    assert "version" in body


def test_health_endpoint() -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["environment"] == "test"
    assert body["version"]


def test_database_health_endpoint() -> None:
    response = client.get("/api/v1/health/db")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"].startswith("sqlite/")
    assert body["latency_ms"] >= 0


def test_unknown_route_returns_404() -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404


def test_openapi_available_in_test_mode() -> None:
    response = client.get("/api/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/api/v1/health" in paths
    assert "/api/v1/health/db" in paths
