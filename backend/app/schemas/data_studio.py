"""Data Studio schemas: datasets, versions, imports and commit results."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.models.enums import DatasetKind, ImportSourceType, ImportStatus


class FieldInfoOut(BaseModel):
    """One canonical field of a dataset kind."""

    name: str
    label: str
    type: str
    required: bool


class DatasetKindInfoOut(BaseModel):
    """A dataset kind and the canonical fields it may contain."""

    value: DatasetKind
    label: str
    fields: list[FieldInfoOut]


class DatasetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    kind: DatasetKind
    source_type: ImportSourceType
    source_name: str
    status: ImportStatus
    row_count: int
    current_version: int
    notes: str
    created_at: datetime
    updated_at: datetime
    # Quality score of the current version (None until something is committed).
    score: float | None = None


class VersionSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    version: int
    row_count: int
    checksum: str
    notes: str
    created_at: datetime
    score: float | None = None


class DatasetDetailOut(DatasetOut):
    """Dataset plus its version history."""

    versions: list[VersionSummaryOut]


class VersionDetailOut(BaseModel):
    """One immutable version: target columns, quality report, checksum."""

    id: int
    dataset_id: int
    version: int
    row_count: int
    columns: list[Any]
    quality: dict[str, Any]
    checksum: str
    notes: str
    created_at: datetime


class ImportOut(BaseModel):
    """One import attempt as the UI sees it (JSON columns mapped explicitly)."""

    id: int
    dataset_id: int | None
    filename: str
    source_type: ImportSourceType
    status: ImportStatus
    rows_total: int
    rows_valid: int
    rows_rejected: int
    mapping: dict[str, str]
    issues: list[Any]
    profile: dict[str, Any]
    error_message: str
    created_at: datetime
    finished_at: datetime | None


class DatasetCreateOut(BaseModel):
    """Response to "import a file as a new dataset"."""

    dataset: DatasetOut
    import_record: ImportOut


class CommitRequest(BaseModel):
    """Column mapping for an import; `dry_run` validates without writing."""

    mapping: dict[str, str]
    dry_run: bool = False


class CommitResultOut(BaseModel):
    """Outcome of validating/committing one import."""

    status: ImportStatus
    dry_run: bool
    rows_total: int
    rows_valid: int
    rows_rejected: int
    issues: list[Any]
    issue_count: int
    quality: dict[str, Any] | None
    version: int | None
    checksum: str
    target_names: list[str]
    message: str


class PreviewOut(BaseModel):
    """Rows of a committed dataset version."""

    columns: list[str]
    rows: list[list[str | None]]
    total_rows: int
    version: int
