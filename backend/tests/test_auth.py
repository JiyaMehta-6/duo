"""Authentication tests: registration, login, token handling."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import login, register


def test_register_returns_token_and_user(client: TestClient) -> None:
    headers = register(client, "alice@example.com", name="Alice")

    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    body = me.json()
    assert body["email"] == "alice@example.com"
    assert body["full_name"] == "Alice"
    assert body["is_active"] is True


def test_register_duplicate_email_is_rejected(client: TestClient) -> None:
    register(client, "alice@example.com")
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "alice@example.com", "password": "another-pass-1"},
    )
    assert response.status_code == 409
    assert "already exists" in response.json()["detail"]


def test_register_requires_strong_enough_password(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "bob@example.com", "password": "short"},
    )
    assert response.status_code == 422  # schema-level minimum length


def test_login_with_wrong_password_fails(client: TestClient) -> None:
    register(client, "alice@example.com", password="correct-horse-battery")
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "wrong-password-x"},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect email or password"


def test_login_for_unknown_account_gives_same_message(client: TestClient) -> None:
    """No account enumeration: unknown email and wrong password are identical."""
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "ghost@example.com", "password": "whatever-pass-1"},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect email or password"


def test_me_requires_authentication(client: TestClient) -> None:
    assert client.get("/api/v1/auth/me").status_code == 401
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-token"}).status_code
        == 401
    )


def test_login_works_after_registration(client: TestClient) -> None:
    register(client, "alice@example.com", password="correct-horse-battery")
    headers = login(client, "alice@example.com")
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200


def test_password_is_hashed_not_stored_in_clear(client: TestClient) -> None:
    from sqlalchemy import select

    from app.db.session import SessionLocal
    from app.models import User

    register(client, "alice@example.com", password="correct-horse-battery")
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "alice@example.com"))
        assert user is not None
        assert user.hashed_password != "correct-horse-battery"
        assert user.hashed_password.startswith("$2")  # bcrypt prefix
