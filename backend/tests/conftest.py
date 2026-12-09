"""Shared pytest fixtures.

Sets an isolated test database *before* the application is imported so tests
never touch the developer's local `data/duo.db`.
"""

from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path
from tempfile import gettempdir
from typing import Any

import pytest
from fastapi.testclient import TestClient

TEST_DB = Path(gettempdir()) / "duo_pytest.db"
if TEST_DB.exists():
    TEST_DB.unlink()

os.environ["DUO_DATABASE_URL"] = f"sqlite:///{TEST_DB}"
os.environ["DUO_ENVIRONMENT"] = "test"
os.environ["DUO_DEBUG"] = "false"
# Data Studio writes uploads and dataset versions to disk; keep that out of the
# developer's `data/` tree while tests run.
os.environ["DUO_IMPORTS_DIR"] = str(Path(gettempdir()) / "duo_pytest_imports")
os.environ["DUO_DATASETS_DIR"] = str(Path(gettempdir()) / "duo_pytest_datasets")


@pytest.fixture(scope="session")
def client() -> Generator[TestClient]:
    """Application client with the schema created once per session."""
    from app.db.base import Base
    from app.db.session import engine
    from app.main import app

    Base.metadata.create_all(engine)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def clean_tables(client: TestClient) -> Generator[None]:
    """Truncate every table after each test for isolation."""
    yield

    from app.db.base import Base
    from app.db.session import engine

    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())


def register(
    client: TestClient, email: str, password: str = "correct-horse-battery", name: str = "Test User"
) -> dict[str, str]:
    """Register a user and return their auth headers."""
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": name},
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def login(client: TestClient, email: str, password: str = "correct-horse-battery") -> dict[str, str]:
    """Log in and return auth headers."""
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def create_workspace(
    client: TestClient, headers: dict[str, str], name: str = "Acme", model: str = "b2c"
) -> dict[str, Any]:
    """Create a workspace for the authenticated user."""
    response = client.post(
        "/api/v1/workspaces",
        json={"name": name, "business_model": model, "description": ""},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()
