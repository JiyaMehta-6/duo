"""Workspace tests: creation, switching, RBAC and data isolation."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import create_workspace, register


def test_create_workspace_makes_creator_the_owner(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers, name="Northwind Goods", model="b2c")

    assert ws["business_model"] == "b2c"
    assert ws["role"] == "owner"
    assert ws["slug"].startswith("northwind-goods")

    members = client.get(f"/api/v1/workspaces/{ws['id']}/members", headers=headers)
    assert members.status_code == 200
    assert members.json()[0]["role"] == "owner"


def test_workspace_switcher_lists_only_my_workspaces(client: TestClient) -> None:
    alice = register(client, "alice@example.com")
    bob = register(client, "bob@example.com")

    create_workspace(client, alice, name="Alice B2C", model="b2c")
    create_workspace(client, alice, name="Alice B2B", model="b2b")
    create_workspace(client, bob, name="Bob Shop", model="b2c")

    alice_list = client.get("/api/v1/workspaces", headers=alice).json()
    assert [w["name"] for w in alice_list] == ["Alice B2C", "Alice B2B"]
    assert all("role" in w for w in alice_list)

    bob_list = client.get("/api/v1/workspaces", headers=bob).json()
    assert [w["name"] for w in bob_list] == ["Bob Shop"]


def test_non_member_cannot_read_workspace(client: TestClient) -> None:
    alice = register(client, "alice@example.com")
    bob = register(client, "bob@example.com")
    ws = create_workspace(client, alice, name="Private Co")

    # 404 (not 403): another workspace's existence must not be leaked.
    response = client.get(f"/api/v1/workspaces/{ws['id']}", headers=bob)
    assert response.status_code == 404


def test_non_member_cannot_list_members_or_mutate(client: TestClient) -> None:
    alice = register(client, "alice@example.com")
    bob = register(client, "bob@example.com")
    ws = create_workspace(client, alice, name="Private Co")

    assert client.get(f"/api/v1/workspaces/{ws['id']}/members", headers=bob).status_code == 404
    assert (
        client.patch(
            f"/api/v1/workspaces/{ws['id']}", json={"name": "Hacked"}, headers=bob
        ).status_code
        == 404
    )


def test_member_roles_are_enforced(client: TestClient) -> None:
    owner = register(client, "owner@example.com")
    analyst = register(client, "analyst@example.com")
    ws = create_workspace(client, owner, name="RBAC Co")

    added = client.post(
        f"/api/v1/workspaces/{ws['id']}/members",
        json={"email": "analyst@example.com", "role": "analyst"},
        headers=owner,
    )
    assert added.status_code == 201
    member_id = added.json()["id"]

    # Analyst can read...
    assert client.get(f"/api/v1/workspaces/{ws['id']}", headers=analyst).status_code == 200
    # ...but not write.
    denied = client.patch(
        f"/api/v1/workspaces/{ws['id']}", json={"name": "Renamed"}, headers=analyst
    )
    assert denied.status_code == 403
    assert "admin" in denied.json()["detail"]  # required role is named in the message

    # Analyst cannot manage members either.
    assert (
        client.post(
            f"/api/v1/workspaces/{ws['id']}/members",
            json={"email": "owner@example.com", "role": "viewer"},
            headers=analyst,
        ).status_code
        == 403
    )

    # Owner can promote the analyst to admin.
    promoted = client.patch(
        f"/api/v1/workspaces/{ws['id']}/members/{member_id}",
        json={"role": "admin"},
        headers=owner,
    )
    assert promoted.status_code == 200
    assert promoted.json()["role"] == "admin"
    # ...and now the admin can write.
    assert (
        client.patch(
            f"/api/v1/workspaces/{ws['id']}", json={"name": "Renamed"}, headers=analyst
        ).status_code
        == 200
    )


def test_only_owner_can_delete_workspace(client: TestClient) -> None:
    owner = register(client, "owner@example.com")
    admin = register(client, "admin@example.com")
    ws = create_workspace(client, owner, name="Doomed Co")

    client.post(
        f"/api/v1/workspaces/{ws['id']}/members",
        json={"email": "admin@example.com", "role": "admin"},
        headers=owner,
    )

    assert client.delete(f"/api/v1/workspaces/{ws['id']}", headers=admin).status_code == 403
    assert client.delete(f"/api/v1/workspaces/{ws['id']}", headers=owner).status_code == 204
    # Workspace is gone for everyone.
    assert client.get(f"/api/v1/workspaces/{ws['id']}", headers=owner).status_code == 404


def test_workspace_must_keep_at_least_one_owner(client: TestClient) -> None:
    owner = register(client, "owner@example.com")
    ws = create_workspace(client, name="Solo Owner", model="b2b", headers=owner)
    members = client.get(f"/api/v1/workspaces/{ws['id']}/members", headers=owner).json()
    owner_member_id = members[0]["id"]

    # Owner tries to demote themselves: blocked (would orphan the workspace).
    response = client.patch(
        f"/api/v1/workspaces/{ws['id']}/members/{owner_member_id}",
        json={"role": "admin"},
        headers=owner,
    )
    assert response.status_code == 409


def test_member_can_leave_but_not_last_owner(client: TestClient) -> None:
    owner = register(client, "owner@example.com")
    viewer = register(client, "viewer@example.com")
    ws = create_workspace(client, owner, name="Team Co")

    added = client.post(
        f"/api/v1/workspaces/{ws['id']}/members",
        json={"email": "viewer@example.com", "role": "viewer"},
        headers=owner,
    ).json()

    # Owner cannot remove themselves as the last owner.
    owner_members = client.get(f"/api/v1/workspaces/{ws['id']}/members", headers=owner).json()
    owner_member = next(m for m in owner_members if m["role"] == "owner")
    assert (
        client.delete(
            f"/api/v1/workspaces/{ws['id']}/members/{owner_member['id']}", headers=owner
        ).status_code
        == 409
    )

    # The viewer can leave voluntarily.
    assert (
        client.delete(
            f"/api/v1/workspaces/{ws['id']}/members/{added['id']}", headers=viewer
        ).status_code
        == 204
    )
    # ...and immediately loses access.
    assert client.get(f"/api/v1/workspaces/{ws['id']}", headers=viewer).status_code == 404


def test_adding_unknown_user_is_rejected(client: TestClient) -> None:
    owner = register(client, "owner@example.com")
    ws = create_workspace(client, owner, name="Ghost Co")
    response = client.post(
        f"/api/v1/workspaces/{ws['id']}/members",
        json={"email": "nobody@example.com", "role": "viewer"},
        headers=owner,
    )
    assert response.status_code == 404


def test_b2b_and_b2c_workspaces_are_distinct(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    b2c = create_workspace(client, headers, name="Shop", model="b2c")
    b2b = create_workspace(client, headers, name="SaaS", model="b2b")

    assert b2c["business_model"] == "b2c"
    assert b2b["business_model"] == "b2b"
    assert b2c["id"] != b2b["id"]

    profile = client.get(f"/api/v1/workspaces/{b2b['id']}/profile", headers=headers).json()
    # Business-model specific defaults are explicit, not shared blindly.
    assert profile["config"]["sales_cycle_days"] == 45

    profile_c = client.get(f"/api/v1/workspaces/{b2c['id']}/profile", headers=headers).json()
    assert "target_repeat_rate" in profile_c["config"]
    assert "sales_cycle_days" not in profile_c["config"]


def test_business_profile_can_be_updated_by_admin(client: TestClient) -> None:
    owner = register(client, "owner@example.com")
    ws = create_workspace(client, owner, name="Profile Co", model="b2b")

    response = client.patch(
        f"/api/v1/workspaces/{ws['id']}/profile",
        json={"legal_name": "Profile Co GmbH", "industry": "software", "currency": "EUR"},
        headers=owner,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["legal_name"] == "Profile Co GmbH"
    assert body["currency"] == "EUR"


def test_security_actions_are_audited(client: TestClient) -> None:
    from sqlalchemy import select

    from app.db.session import SessionLocal
    from app.models import AuditLog

    headers = register(client, "owner@example.com")
    create_workspace(client, headers, name="Audited Co")

    with SessionLocal() as db:
        actions = db.scalars(select(AuditLog.action)).all()

    assert "user.register" in actions
    assert "workspace.create" in actions
