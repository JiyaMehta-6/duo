"""Data Studio API: upload -> map -> validate -> commit -> preview, plus RBAC.

These exercise the whole HTTP surface end to end against the real parsers and
the real (temporary) storage directories, so a regression anywhere in the
pipeline shows up here.
"""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import create_workspace, register
from tests.xlsx_builder import build_xlsx

CUSTOMERS_CSV = (
    b"client_code,email,country,ltv,joined\n"
    b"C-1,ana@example.com,PT,120.5,15/01/2024\n"
    b"C-2,bo@example.com,ES,99,02/03/2024\n"
    b"C-3,carol@example.com,FR,not-a-number,01/04/2024\n"
)

SUGGESTED_MAPPING = {
    "client_code": "customer_id",
    "email": "email",
    "country": "country",
    "ltv": "lifetime_value",
    "joined": "",
}


def upload(
    client: TestClient,
    headers: dict[str, str],
    workspace_id: int,
    content: bytes = CUSTOMERS_CSV,
    filename: str = "customers.csv",
    kind: str = "customers",
    name: str = "Customers",
):
    """POST a file as a new dataset."""
    return client.post(
        f"/api/v1/workspaces/{workspace_id}/datasets",
        files={"file": (filename, content, "text/csv")},
        data={"name": name, "kind": kind},
        headers=headers,
    )


def commit(
    client: TestClient,
    headers: dict[str, str],
    workspace_id: int,
    import_id: int,
    mapping: dict[str, str],
    dry_run: bool = False,
):
    """POST a mapping to the commit endpoint."""
    return client.post(
        f"/api/v1/workspaces/{workspace_id}/imports/{import_id}/commit",
        json={"mapping": mapping, "dry_run": dry_run},
        headers=headers,
    )


# ------------------------------------------------------------- happy path


def test_full_import_flow_upload_commit_preview(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers, name="Flow Co", model="b2c")
    wid = ws["id"]

    created = upload(client, headers, wid)
    assert created.status_code == 201, created.text
    body = created.json()
    dataset, record = body["dataset"], body["import_record"]

    assert dataset["name"] == "Customers"
    assert dataset["kind"] == "customers"
    assert dataset["source_type"] == "csv"
    assert dataset["status"] == "pending"
    assert dataset["current_version"] == 0
    assert dataset["row_count"] == 0
    assert dataset["score"] is None

    # The profile is computed at upload time and drives the mapping screen.
    profile = record["profile"]
    assert record["filename"] == "customers.csv"
    assert record["status"] == "pending"
    assert profile["total_rows"] == 3
    assert profile["suggested_mapping"] == SUGGESTED_MAPPING
    assert profile["meta"]["delimiter"] == ","
    assert [column["name"] for column in profile["columns"]] == [
        "client_code",
        "email",
        "country",
        "ltv",
        "joined",
    ]
    assert profile["columns"][3]["inferred_type"] == "string"  # 2/3 numbers + junk
    assert len(profile["preview"]) == 3

    # A dry run validates without creating a version.
    dry = commit(client, headers, wid, record["id"], SUGGESTED_MAPPING, dry_run=True)
    assert dry.status_code == 200, dry.text
    dry_body = dry.json()
    assert dry_body["dry_run"] is True
    assert dry_body["rows_total"] == 3
    assert dry_body["rows_valid"] == 2
    assert dry_body["rows_rejected"] == 1
    assert dry_body["version"] is None
    assert 0.0 < dry_body["quality"]["score"] <= 1.0

    still = client.get(f"/api/v1/workspaces/{wid}/datasets/{dataset['id']}", headers=headers)
    assert still.json()["current_version"] == 0

    # The real commit writes version 1.
    done = commit(client, headers, wid, record["id"], SUGGESTED_MAPPING)
    assert done.status_code == 200, done.text
    done_body = done.json()
    assert done_body["status"] == "completed"
    assert done_body["version"] == 1
    assert done_body["rows_valid"] == 2
    assert done_body["rows_rejected"] == 1
    assert len(done_body["checksum"]) == 64
    assert done_body["target_names"] == [
        "customer_id",
        "email",
        "country",
        "lifetime_value",
    ]
    # The rejected row is reported with its file row number and column.
    assert done_body["issues"][0]["row"] == 4
    assert done_body["issues"][0]["column"] == "lifetime_value"
    assert done_body["issue_count"] >= 1

    detail = client.get(f"/api/v1/workspaces/{wid}/datasets/{dataset['id']}", headers=headers)
    assert detail.status_code == 200
    detail_body = detail.json()
    assert detail_body["current_version"] == 1
    assert detail_body["row_count"] == 2
    assert detail_body["status"] == "completed"
    assert detail_body["score"] is not None
    assert [version["version"] for version in detail_body["versions"]] == [1]
    assert detail_body["versions"][0]["row_count"] == 2

    preview = client.get(
        f"/api/v1/workspaces/{wid}/datasets/{dataset['id']}/preview", headers=headers
    )
    assert preview.status_code == 200, preview.text
    preview_body = preview.json()
    assert preview_body["columns"] == [
        "customer_id",
        "email",
        "country",
        "lifetime_value",
    ]
    assert preview_body["total_rows"] == 2
    assert preview_body["rows"][0][0] == "C-1"
    assert preview_body["rows"][0][3] == "120.5"
    # The unmapped `joined` column does not appear in the committed version.
    assert len(preview_body["columns"]) == 4

    version = client.get(
        f"/api/v1/workspaces/{wid}/datasets/{dataset['id']}/versions/1", headers=headers
    )
    assert version.status_code == 200
    version_body = version.json()
    assert version_body["row_count"] == 2
    assert len(version_body["checksum"]) == 64
    assert version_body["columns"][0]["name"] == "customer_id"
    assert version_body["quality"]["rows_valid"] == 2
    assert version_body["quality"]["has_identifier"] is True

    listed = client.get(f"/api/v1/workspaces/{wid}/datasets", headers=headers)
    assert listed.status_code == 200
    items = listed.json()
    assert len(items) == 1
    assert items[0]["score"] is not None


def test_second_import_makes_a_new_version(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers, name="Versions Co", model="b2c")
    wid = ws["id"]

    created = upload(client, headers, wid).json()
    dataset, first = created["dataset"], created["import_record"]
    commit(client, headers, wid, first["id"], SUGGESTED_MAPPING)

    second_content = b"client_code,email,country,ltv\nC-4,di@example.com,DE,50\n"
    second = client.post(
        f"/api/v1/workspaces/{wid}/datasets/{dataset['id']}/imports",
        files={"file": ("more.csv", second_content, "text/csv")},
        headers=headers,
    )
    assert second.status_code == 201, second.text
    record = second.json()
    assert record["profile"]["total_rows"] == 1
    assert record["profile"]["suggested_mapping"]["client_code"] == "customer_id"

    done = commit(client, headers, wid, record["id"], record["profile"]["suggested_mapping"])
    assert done.status_code == 200, done.text
    assert done.json()["version"] == 2

    detail = client.get(f"/api/v1/workspaces/{wid}/datasets/{dataset['id']}", headers=headers)
    body = detail.json()
    assert body["current_version"] == 2
    assert body["row_count"] == 1  # version 2 replaces version 1 entirely
    assert [version["version"] for version in body["versions"]] == [2, 1]


def test_xlsx_upload_is_profiled_and_committed(client: TestClient, tmp_path: Path) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers, name="Sheet Co", model="b2c")
    wid = ws["id"]

    path = build_xlsx(
        tmp_path / "book.xlsx",
        [("Orders", [["region", "orders"], ["EMEA", 10], ["APAC", 7]])],
    )
    created = upload(
        client, headers, wid, content=path.read_bytes(), filename="book.xlsx", kind="custom",
        name="Regions",
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["dataset"]["source_type"] == "excel"
    profile = body["import_record"]["profile"]
    assert profile["meta"]["sheets"] == ["Orders"]
    assert profile["suggested_mapping"] == {"region": "region", "orders": "orders"}
    assert profile["columns"][1]["inferred_type"] == "integer"

    done = commit(client, headers, wid, body["import_record"]["id"], profile["suggested_mapping"])
    assert done.status_code == 200, done.text
    assert done.json()["rows_valid"] == 2

    preview = client.get(
        f"/api/v1/workspaces/{wid}/datasets/{body['dataset']['id']}/preview", headers=headers
    )
    assert preview.json()["columns"] == ["region", "orders"]
    assert preview.json()["rows"] == [["EMEA", "10"], ["APAC", "7"]]


def test_preview_before_any_commit_is_rejected(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers, name="Early Co", model="b2c")
    dataset = upload(client, headers, ws["id"]).json()["dataset"]

    response = client.get(
        f"/api/v1/workspaces/{ws['id']}/datasets/{dataset['id']}/preview", headers=headers
    )
    assert response.status_code == 409
    assert "no committed version" in response.json()["detail"]


def test_all_rows_invalid_marks_the_import_failed(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers, name="Bad Co", model="b2c")
    wid = ws["id"]

    content = b"client_code,ltv\nX-1,abc\nX-2,xyz\n"
    created = upload(client, headers, wid, content=content, name="Bad").json()
    dataset, record = created["dataset"], created["import_record"]

    done = commit(client, headers, wid, record["id"], {"client_code": "customer_id", "ltv": "lifetime_value"})
    assert done.status_code == 200, done.text
    body = done.json()
    assert body["status"] == "failed"
    assert body["version"] is None
    assert body["rows_valid"] == 0
    assert body["rows_rejected"] == 2
    assert "None of the 2 rows" in body["message"]

    detail = client.get(f"/api/v1/workspaces/{wid}/datasets/{dataset['id']}", headers=headers)
    assert detail.json()["current_version"] == 0


# ------------------------------------------------------------ mapping errors


def test_mapping_errors_are_reported_as_422(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers, name="Map Co", model="b2c")
    wid = ws["id"]
    record = upload(client, headers, wid).json()["import_record"]

    # Required canonical field missing.
    missing = commit(client, headers, wid, record["id"], {"email": "email"})
    assert missing.status_code == 422
    assert "customer_id" in missing.json()["detail"]

    # Two source columns mapped to the same target.
    duplicate = commit(
        client, headers, wid, record["id"],
        {"client_code": "customer_id", "email": "customer_id"},
    )
    assert duplicate.status_code == 422
    assert "both mapped to" in duplicate.json()["detail"]

    # Mapping references a column the file does not have.
    ghost = commit(client, headers, wid, record["id"], {"nope": "email"})
    assert ghost.status_code == 422
    assert "unknown column" in ghost.json()["detail"]

    # Nothing was committed by any of the failed attempts.
    datasets = client.get(f"/api/v1/workspaces/{wid}/datasets", headers=headers).json()
    assert datasets[0]["current_version"] == 0


def test_empty_mapping_is_rejected(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers, name="Empty Co", model="b2c")
    record = upload(client, headers, ws["id"]).json()["import_record"]

    response = commit(client, headers, ws["id"], record["id"], {})
    assert response.status_code == 422
    assert "at least one" in response.json()["detail"]


# -------------------------------------------------------------- bad uploads


def test_unsupported_file_type_is_rejected(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers, name="Pdf Co", model="b2c")

    response = upload(
        client, headers, ws["id"], content=b"%PDF-1.4 fake", filename="report.pdf", kind="custom"
    )
    assert response.status_code == 400
    assert "Unsupported file type" in response.json()["detail"]


def test_header_only_file_is_rejected(client: TestClient) -> None:
    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers, name="Empty File Co", model="b2c")

    response = upload(client, headers, ws["id"], content=b"a,b,c\n")
    assert response.status_code == 400
    assert "no data rows" in response.json()["detail"]


def test_upload_requires_authentication(client: TestClient) -> None:
    response = client.post(
        "/api/v1/workspaces/1/datasets",
        files={"file": ("x.csv", b"a,b\n1,2\n", "text/csv")},
    )
    assert response.status_code == 401


# ------------------------------------------------------------------- RBAC


def test_viewer_can_read_but_not_import(client: TestClient) -> None:
    owner = register(client, "owner@example.com")
    viewer = register(client, "viewer@example.com")
    ws = create_workspace(client, owner, name="Rbac Co", model="b2c")
    wid = ws["id"]
    client.post(
        f"/api/v1/workspaces/{wid}/members",
        json={"email": "viewer@example.com", "role": "viewer"},
        headers=owner,
    )
    upload(client, owner, wid)

    # Reading is open to every member...
    assert client.get(f"/api/v1/workspaces/{wid}/datasets", headers=viewer).status_code == 200
    # ...importing requires data:write (analyst+).
    denied = upload(client, viewer, wid)
    assert denied.status_code == 403
    assert "data:write" in denied.json()["detail"]


def test_analyst_can_import_but_not_delete(client: TestClient) -> None:
    owner = register(client, "owner@example.com")
    analyst = register(client, "analyst@example.com")
    ws = create_workspace(client, owner, name="Analyst Co", model="b2c")
    wid = ws["id"]
    client.post(
        f"/api/v1/workspaces/{wid}/members",
        json={"email": "analyst@example.com", "role": "analyst"},
        headers=owner,
    )

    created = upload(client, analyst, wid)
    assert created.status_code == 201
    dataset_id = created.json()["dataset"]["id"]

    # Analyst holds data:write, so importing is allowed...
    record = created.json()["import_record"]
    done = commit(client, analyst, wid, record["id"], SUGGESTED_MAPPING)
    assert done.status_code == 200
    assert done.json()["version"] == 1

    # ...but deleting needs workspace:write (admin+).
    denied = client.delete(f"/api/v1/workspaces/{wid}/datasets/{dataset_id}", headers=analyst)
    assert denied.status_code == 403
    assert "workspace:write" in denied.json()["detail"]

    # The owner (admin+) can delete.
    removed = client.delete(f"/api/v1/workspaces/{wid}/datasets/{dataset_id}", headers=owner)
    assert removed.status_code == 204
    assert (
        client.get(f"/api/v1/workspaces/{wid}/datasets/{dataset_id}", headers=owner).status_code
        == 404
    )


def test_cross_workspace_access_returns_404(client: TestClient) -> None:
    alice = register(client, "alice@example.com")
    bob = register(client, "bob@example.com")
    alice_ws = create_workspace(client, alice, name="Alice Data", model="b2c")
    bob_ws = create_workspace(client, bob, name="Bob Data", model="b2c")

    dataset = upload(client, alice, alice_ws["id"]).json()["dataset"]
    record = upload(client, alice, alice_ws["id"]).json()["import_record"]

    # Bob's token against Alice's workspace paths.
    assert (
        client.get(f"/api/v1/workspaces/{alice_ws['id']}/datasets", headers=bob).status_code == 404
    )
    assert (
        client.get(
            f"/api/v1/workspaces/{alice_ws['id']}/datasets/{dataset['id']}", headers=bob
        ).status_code
        == 404
    )
    # Alice's dataset id reached through Bob's workspace path.
    assert (
        client.get(
            f"/api/v1/workspaces/{bob_ws['id']}/datasets/{dataset['id']}", headers=alice
        ).status_code
        == 404
    )
    assert (
        commit(
            client, bob, bob_ws["id"], record["id"], {"client_code": "customer_id"}
        ).status_code
        == 404
    )
    # And Alice never sees Bob's (empty) list.
    assert client.get(f"/api/v1/workspaces/{bob_ws['id']}/datasets", headers=alice).status_code == 404

    # Unknown ids inside one's own workspace are 404 too.
    assert (
        client.get(f"/api/v1/workspaces/{alice_ws['id']}/datasets/99999", headers=alice).status_code
        == 404
    )


# ------------------------------------------------------------- metadata


def test_dataset_fields_metadata_is_served(client: TestClient) -> None:
    owner = register(client, "owner@example.com")
    viewer = register(client, "viewer@example.com")
    outsider = register(client, "outsider@example.com")
    ws = create_workspace(client, owner, name="Meta Co", model="b2c")
    client.post(
        f"/api/v1/workspaces/{ws['id']}/members",
        json={"email": "viewer@example.com", "role": "viewer"},
        headers=owner,
    )

    response = client.get(f"/api/v1/workspaces/{ws['id']}/dataset-fields", headers=owner)
    assert response.status_code == 200, response.text
    kinds = {kind["value"]: kind for kind in response.json()}

    assert set(kinds) == {
        "customers", "products", "transactions", "accounts", "subscriptions",
        "events", "competitors", "features", "custom",
    }
    customer_fields = {field["name"]: field for field in kinds["customers"]["fields"]}
    assert customer_fields["customer_id"]["required"] is True
    assert customer_fields["customer_id"]["label"] == "Customer ID"
    assert customer_fields["lifetime_value"]["type"] == "number"
    assert kinds["customers"]["label"] == "B2C customers"
    # `custom` has no canonical fields: every column is free-form.
    assert kinds["custom"]["fields"] == []

    # Metadata is readable by viewers and hidden from non-members.
    assert (
        client.get(f"/api/v1/workspaces/{ws['id']}/dataset-fields", headers=viewer).status_code
        == 200
    )
    assert (
        client.get(f"/api/v1/workspaces/{ws['id']}/dataset-fields", headers=outsider).status_code
        == 404
    )


# ----------------------------------------------------------------- audit


def test_dataset_actions_are_audited(client: TestClient) -> None:
    from sqlalchemy import select

    from app.db.session import SessionLocal
    from app.models import AuditLog

    headers = register(client, "owner@example.com")
    ws = create_workspace(client, headers, name="Audit Co", model="b2c")
    record = upload(client, headers, ws["id"]).json()["import_record"]
    commit(client, headers, ws["id"], record["id"], SUGGESTED_MAPPING)

    with SessionLocal() as db:
        actions = db.scalars(select(AuditLog.action)).all()

    assert "dataset.create" in actions
    assert "dataset.commit" in actions
