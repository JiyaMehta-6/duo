"""Query budgets: list endpoints must not issue per-row queries (Phase 11).

Each test counts the SQL statements one request executes, then grows the
underlying table tenfold and counts again. The counts must be **equal** — a
rising count is the signature of an N+1 pattern, which is exactly what this
phase removed (selectinload for stories/outcomes/runs/results, one shared
evidence cache per backlog list).
"""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager

from fastapi.testclient import TestClient
from sqlalchemy import event

from app.db.session import SessionLocal, engine
from app.models.decisions import Recommendation, RecommendationOutcome
from app.models.enums import ExperimentStatus, ModelRunStatus, ModelTaskType
from app.models.ml import ModelRegistry, ModelRun
from app.models.product import Experiment, ExperimentResult, FeatureRequest, UserStory
from tests.conftest import create_workspace, register

# Generous ceiling: auth, workspace resolution and the two count queries are
# constant, so a healthy list stays well under this at any size.
BUDGET = 12


@contextmanager
def count_sql() -> Generator[list[str]]:
    statements: list[str] = []

    def before(conn, cursor, statement, parameters, context, executemany) -> None:
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", before)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", before)


def measure(client: TestClient, headers: dict[str, str], url: str) -> tuple[int, int]:
    """(status code, SQL statements executed) for one GET."""
    with count_sql() as statements:
        response = client.get(url, headers=headers)
    return response.status_code, len(statements)


def seed_recommendations(ws: int, count: int, outcomes_each: int = 2) -> int:
    """Insert `count` recommendations with outcomes; returns the first id."""
    db = SessionLocal()
    try:
        first = 0
        for index in range(count):
            rec = Recommendation(workspace_id=ws, title=f"Rec {index}")
            db.add(rec)
            db.flush()
            if index == 0:
                first = int(rec.id)
            for n in range(outcomes_each):
                db.add(
                    RecommendationOutcome(
                        recommendation_id=rec.id,
                        was_useful=n % 2 == 0,
                        metric_before=100,
                        metric_after=150,
                    )
                )
        db.commit()
        return first
    finally:
        db.close()


def seed_features(ws: int, count: int, evidence_ref: str, stories_each: int = 2) -> None:
    """Alternating decision/manual backlog items, each with stories."""
    db = SessionLocal()
    try:
        for index in range(count):
            source = "decision" if index % 2 == 0 else "manual"
            item = FeatureRequest(
                workspace_id=ws,
                title=f"Feature {index}",
                source=source,
                evidence_ref=evidence_ref if source == "decision" else "",
                rice_score=float(index),
            )
            db.add(item)
            db.flush()
            for n in range(stories_each):
                db.add(
                    UserStory(
                        workspace_id=ws,
                        feature_request_id=item.id,
                        title=f"Story {n}",
                    )
                )
        db.commit()
    finally:
        db.close()


def seed_models(ws: int, count: int, runs_each: int) -> None:
    db = SessionLocal()
    try:
        for index in range(count):
            model = ModelRegistry(
                workspace_id=ws,
                model_key=f"model_{index}",
                display_name=f"Model {index}",
                task_type=ModelTaskType.FORECASTING,
                algorithm="ols",
            )
            db.add(model)
            db.flush()
            for version in range(1, runs_each + 1):
                db.add(
                    ModelRun(
                        model_id=model.id,
                        version=version,
                        status=ModelRunStatus.SUCCEEDED,
                    )
                )
        db.commit()
    finally:
        db.close()


def seed_experiments(ws: int, count: int, results_each: int) -> None:
    db = SessionLocal()
    try:
        for index in range(count):
            exp = Experiment(
                workspace_id=ws,
                name=f"Exp {index}",
                status=ExperimentStatus.COMPLETED,
            )
            db.add(exp)
            db.flush()
            for variant in range(results_each):
                db.add(
                    ExperimentResult(
                        experiment_id=exp.id,
                        variant=f"v{variant}",
                        sample_size=100,
                        metric_value=0.2,
                        conversion_rate=0.2,
                    )
                )
        db.commit()
    finally:
        db.close()


def assert_constant(endpoint: str, small: tuple[int, int], large: tuple[int, int]) -> None:
    status_small, count_small = small
    status_large, count_large = large
    assert status_small == 200 and status_large == 200, endpoint
    assert count_large == count_small, (
        f"{endpoint}: query count grew with row count "
        f"({count_small} -> {count_large}) — an N+1 pattern is back"
    )
    assert count_small <= BUDGET, f"{endpoint}: {count_small} SQL statements for a small list"


def test_recommendation_list_queries_do_not_scale_with_rows(client: TestClient) -> None:
    headers = register(client, "perf-decisions@example.com")
    ws = create_workspace(client, headers)["id"]
    url = f"/api/v1/workspaces/{ws}/decisions/recommendations"

    seed_recommendations(ws, 5)
    small = measure(client, headers, url)
    seed_recommendations(ws, 45)
    large = measure(client, headers, url)
    assert_constant("decisions list", small, large)

    # The rows themselves still arrive, with every outcome attached.
    response = client.get(url, headers=headers)
    payload = response.json()
    assert payload["total"] == 50
    assert all(len(item["outcomes"]) == 2 for item in payload["items"])


def test_backlog_queries_do_not_scale_with_rows(client: TestClient) -> None:
    headers = register(client, "perf-backlog@example.com")
    ws = create_workspace(client, headers)["id"]
    rec_id = seed_recommendations(ws, 1, outcomes_each=0)
    url = f"/api/v1/workspaces/{ws}/backlog"

    seed_features(ws, 5, str(rec_id))
    small = measure(client, headers, url)
    seed_features(ws, 45, str(rec_id))
    large = measure(client, headers, url)
    assert_constant("backlog list", small, large)

    payload = client.get(url, headers=headers).json()
    assert payload["total"] == 50
    # Evidence resolved from the shared cache, not per item.
    decision_items = [item for item in payload["items"] if item["source"] == "decision"]
    assert decision_items and all(item["evidence"]["resolved"] for item in decision_items)
    assert all(len(item["stories"]) == 2 for item in payload["items"])


def test_model_registry_queries_do_not_scale_with_rows(client: TestClient) -> None:
    headers = register(client, "perf-models@example.com")
    ws = create_workspace(client, headers)["id"]
    url = f"/api/v1/workspaces/{ws}/models"

    seed_models(ws, 3, runs_each=3)
    small = measure(client, headers, url)
    seed_models(ws, 10, runs_each=5)
    large = measure(client, headers, url)
    assert_constant("models list", small, large)

    payload = client.get(url, headers=headers).json()
    assert len(payload["models"]) == 13
    assert sum(len(model["runs"]) for model in payload["models"]) == 59


def test_experiment_list_queries_do_not_scale_with_rows(client: TestClient) -> None:
    headers = register(client, "perf-experiments@example.com")
    ws = create_workspace(client, headers)["id"]
    url = f"/api/v1/workspaces/{ws}/experiments"

    seed_experiments(ws, 3, results_each=3)
    small = measure(client, headers, url)
    seed_experiments(ws, 15, results_each=3)
    large = measure(client, headers, url)
    assert_constant("experiments list", small, large)

    payload = client.get(url, headers=headers).json()
    assert len(payload["experiments"]) == 18
