"""Data Studio endpoints: datasets, uploads, mapping, validation and versions.

Authorisation uses the `data:*` capabilities declared in
`app.core.constants.PERMISSIONS`: reading is open to every member, importing
and committing require at least the analyst role, deleting a dataset requires
admin. Every lookup is scoped to the caller's workspace, so a dataset id from
another workspace returns 404 exactly like a missing one.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import delete, select

from app.api.deps import DbSession, WorkspaceContext, require_permission
from app.core.audit import log_audit
from app.core.config import settings
from app.models import DataImport, Dataset, DatasetVersion, ImportSourceType, ImportStatus
from app.models.base import utcnow
from app.models.enums import DatasetKind
from app.schemas import (
    CommitRequest,
    CommitResultOut,
    DatasetCreateOut,
    DatasetDetailOut,
    DatasetKindInfoOut,
    DatasetOut,
    FieldInfoOut,
    ImportOut,
    PreviewOut,
    VersionDetailOut,
    VersionSummaryOut,
)
from app.services.fields import KIND_LABELS, fields_for
from app.services.ingest import (
    ImportProfile,
    commit_import,
    compile_targets,
    profile_upload,
    remove_dataset_files,
    remove_upload,
    save_upload,
    version_path,
)
from app.services.parsing import ParseError, open_table
from app.services.quality import MappingError

router = APIRouter(prefix="/workspaces", tags=["data-studio"])

ReadAccess = Annotated[WorkspaceContext, Depends(require_permission("data:read"))]
WriteAccess = Annotated[WorkspaceContext, Depends(require_permission("data:write"))]
AdminAccess = Annotated[WorkspaceContext, Depends(require_permission("workspace:write"))]


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _dataset_or_404(db: DbSession, workspace_id: int, dataset_id: int) -> Dataset:
    dataset = db.scalar(
        select(Dataset).where(Dataset.id == dataset_id, Dataset.workspace_id == workspace_id)
    )
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return dataset


def _import_or_404(db: DbSession, workspace_id: int, import_id: int) -> DataImport:
    record = db.scalar(
        select(DataImport).where(
            DataImport.id == import_id, DataImport.workspace_id == workspace_id
        )
    )
    if record is None:
        raise HTTPException(status_code=404, detail="Import not found")
    return record


def _score(quality: Any) -> float | None:
    if isinstance(quality, dict):
        value = quality.get("score")
        if isinstance(value, int | float):
            return float(value)
    return None


def _dataset_out(dataset: Dataset, score: float | None = None) -> DatasetOut:
    return DatasetOut.model_validate(dataset).model_copy(update={"score": score})


def _version_summary(version: DatasetVersion) -> VersionSummaryOut:
    return VersionSummaryOut(
        id=version.id,
        version=version.version,
        row_count=version.row_count,
        checksum=version.checksum,
        notes=version.notes,
        created_at=version.created_at,
        score=_score(version.quality_json),
    )


def _import_out(record: DataImport) -> ImportOut:
    return ImportOut(
        id=record.id,
        dataset_id=record.dataset_id,
        filename=record.filename,
        source_type=record.source_type,
        status=record.status,
        rows_total=record.rows_total,
        rows_valid=record.rows_valid,
        rows_rejected=record.rows_rejected,
        mapping=record.mapping_json,
        issues=record.issues_json,
        profile=record.profile_json,
        error_message=record.error_message,
        created_at=record.created_at,
        finished_at=record.finished_at,
    )


async def _receive_upload(
    ctx: WorkspaceContext,
    file: UploadFile,
    kind: DatasetKind,
    sheet: str | None,
) -> tuple[Path, ImportSourceType, ImportProfile]:
    """Read, store and profile an uploaded file.

    Raises `HTTPException` (400 for an unusable file, 413 when too large) and
    cleans up the stored bytes when profiling fails.
    """
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=(
                f"The file is larger than the {settings.max_upload_mb} MB import limit. "
                "Split it and import the parts separately."
            ),
        )

    filename = (file.filename or "upload.csv").strip() or "upload.csv"
    try:
        path, source_type_text = save_upload(ctx.workspace_id, filename, data)
    except ParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        profile = profile_upload(path, source_type_text, kind, sheet)
    except ParseError as exc:
        remove_upload(path)
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return path, ImportSourceType(source_type_text), profile


# --------------------------------------------------------------------------- #
# Datasets
# --------------------------------------------------------------------------- #


@router.get("/{workspace_id}/dataset-fields", response_model=list[DatasetKindInfoOut])
def list_dataset_fields(ctx: ReadAccess) -> list[DatasetKindInfoOut]:
    """Kinds and their canonical fields, so the mapping screen never guesses.

    Static metadata (identical for every workspace) but served through the
    workspace authorisation chain like everything else.
    """
    return [
        DatasetKindInfoOut(
            value=kind,
            label=KIND_LABELS[kind],
            fields=[
                FieldInfoOut(name=field.name, label=field.label, type=field.type, required=field.required)
                for field in fields_for(kind)
            ],
        )
        for kind in DatasetKind
    ]


@router.get("/{workspace_id}/datasets", response_model=list[DatasetOut])
def list_datasets(
    ctx: ReadAccess,
    db: DbSession,
) -> list[DatasetOut]:
    """Every dataset in the workspace, newest first, with its quality score."""
    datasets = db.scalars(
        select(Dataset)
        .where(Dataset.workspace_id == ctx.workspace_id)
        .order_by(Dataset.updated_at.desc(), Dataset.id.desc())
    ).all()
    if not datasets:
        return []

    versions = db.scalars(
        select(DatasetVersion).where(
            DatasetVersion.dataset_id.in_([dataset.id for dataset in datasets])
        )
    ).all()
    latest: dict[int, DatasetVersion] = {}
    for version in versions:
        current = latest.get(version.dataset_id)
        if current is None or version.version > current.version:
            latest[version.dataset_id] = version

    return [
        _dataset_out(dataset, _score(latest[dataset.id].quality_json) if dataset.id in latest else None)
        for dataset in datasets
    ]


@router.post(
    "/{workspace_id}/datasets",
    response_model=DatasetCreateOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_dataset(
    ctx: WriteAccess,
    db: DbSession,
    file: Annotated[UploadFile, File(...)],
    name: Annotated[str | None, Form()] = None,
    kind: Annotated[DatasetKind, Form()] = DatasetKind.CUSTOM,
    sheet: Annotated[str | None, Form()] = None,
) -> DatasetCreateOut:
    """Import a file as a new dataset (analyst+).

    Creates the dataset and the first import record in one step; nothing is
    written to the dataset until the import is committed with a mapping.
    """
    path, source_type, profile = await _receive_upload(ctx, file, kind, sheet)

    fallback = Path(file.filename or "upload").stem.strip() or "Untitled dataset"
    dataset_name = (name or fallback).strip()[:160] or "Untitled dataset"

    dataset = Dataset(
        workspace_id=ctx.workspace_id,
        name=dataset_name,
        kind=kind,
        source_type=source_type,
        source_name=(file.filename or "")[:255],
        status=ImportStatus.PENDING,
        row_count=0,
        current_version=0,
        notes="",
        created_by_id=ctx.user_id,
    )
    db.add(dataset)
    db.flush()

    record = DataImport(
        workspace_id=ctx.workspace_id,
        dataset_id=dataset.id,
        filename=(file.filename or "")[:255],
        source_type=source_type,
        status=ImportStatus.PENDING,
        mapping_json=profile.suggested_mapping,
        profile_json=profile.as_dict(),
        storage_path=str(path),
        created_by_id=ctx.user_id,
    )
    db.add(record)
    log_audit(
        db,
        action="dataset.create",
        user_id=ctx.user_id,
        workspace_id=ctx.workspace_id,
        entity_type="dataset",
        entity_id=dataset.id,
        details={"kind": kind.value, "rows": profile.total_rows, "file": record.filename},
        message=f"Dataset '{dataset.name}' created from {record.filename}",
    )
    db.commit()
    db.refresh(dataset)
    db.refresh(record)
    return DatasetCreateOut(dataset=_dataset_out(dataset), import_record=_import_out(record))


@router.get("/{workspace_id}/datasets/{dataset_id}", response_model=DatasetDetailOut)
def get_dataset(
    ctx: ReadAccess,
    db: DbSession,
    dataset_id: int,
) -> DatasetDetailOut:
    """One dataset with its full version history."""
    dataset = _dataset_or_404(db, ctx.workspace_id, dataset_id)
    versions = db.scalars(
        select(DatasetVersion)
        .where(DatasetVersion.dataset_id == dataset.id)
        .order_by(DatasetVersion.version.desc())
    ).all()
    score = _score(versions[0].quality_json) if versions else None
    return DatasetDetailOut.model_validate(dataset).model_copy(
        update={
            "score": score,
            "versions": [_version_summary(version) for version in versions],
        }
    )


@router.delete("/{workspace_id}/datasets/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dataset(
    ctx: AdminAccess,
    db: DbSession,
    dataset_id: int,
) -> None:
    """Delete a dataset, its versions and its stored files (admin only)."""
    dataset = _dataset_or_404(db, ctx.workspace_id, dataset_id)
    name, versions = dataset.name, dataset.current_version

    uploads = db.scalars(
        select(DataImport.storage_path).where(
            DataImport.dataset_id == dataset.id,
            DataImport.workspace_id == ctx.workspace_id,
        )
    ).all()
    dataset_id_to_remove = dataset.id

    db.execute(delete(Dataset).where(Dataset.id == dataset_id_to_remove))
    for storage_path in uploads:
        if storage_path:
            remove_upload(Path(storage_path))
    remove_dataset_files(dataset_id_to_remove)

    log_audit(
        db,
        action="dataset.delete",
        user_id=ctx.user_id,
        workspace_id=ctx.workspace_id,
        entity_type="dataset",
        entity_id=dataset_id_to_remove,
        details={"name": name, "versions": versions},
        message=f"Dataset '{name}' deleted",
    )
    db.commit()


# --------------------------------------------------------------------------- #
# Imports
# --------------------------------------------------------------------------- #


@router.post(
    "/{workspace_id}/datasets/{dataset_id}/imports",
    response_model=ImportOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_import(
    ctx: WriteAccess,
    db: DbSession,
    dataset_id: int,
    file: Annotated[UploadFile, File(...)],
    sheet: Annotated[str | None, Form()] = None,
) -> ImportOut:
    """Upload another file for an existing dataset; committing makes a new version."""
    dataset = _dataset_or_404(db, ctx.workspace_id, dataset_id)
    # SQLite hands back the stored value as a plain str; restore the enum.
    path, source_type, profile = await _receive_upload(
        ctx, file, DatasetKind(dataset.kind), sheet
    )

    record = DataImport(
        workspace_id=ctx.workspace_id,
        dataset_id=dataset.id,
        filename=(file.filename or "")[:255],
        source_type=source_type,
        status=ImportStatus.PENDING,
        mapping_json=profile.suggested_mapping,
        profile_json=profile.as_dict(),
        storage_path=str(path),
        created_by_id=ctx.user_id,
    )
    db.add(record)
    log_audit(
        db,
        action="dataset.upload",
        user_id=ctx.user_id,
        workspace_id=ctx.workspace_id,
        entity_type="dataset",
        entity_id=dataset.id,
        details={"rows": profile.total_rows, "file": record.filename},
        message=f"{record.filename} uploaded for dataset '{dataset.name}'",
    )
    db.commit()
    db.refresh(record)
    return _import_out(record)


@router.get("/{workspace_id}/imports/{import_id}", response_model=ImportOut)
def get_import(
    ctx: ReadAccess,
    db: DbSession,
    import_id: int,
) -> ImportOut:
    """One import with its stored profile, mapping and validation findings."""
    return _import_out(_import_or_404(db, ctx.workspace_id, import_id))


@router.post("/{workspace_id}/imports/{import_id}/commit", response_model=CommitResultOut)
def run_commit(
    payload: CommitRequest,
    ctx: WriteAccess,
    db: DbSession,
    import_id: int,
) -> CommitResultOut:
    """Validate an import against a column mapping and, unless `dry_run`, commit it.

    A dry run returns the same counts, issues and quality report without
    writing a version, which is what the mapping screen uses to show the user
    what will happen before they commit.
    """
    record = _import_or_404(db, ctx.workspace_id, import_id)
    if record.dataset_id is None:
        raise HTTPException(
            status_code=409, detail="This import is no longer attached to a dataset"
        )
    dataset = _dataset_or_404(db, ctx.workspace_id, record.dataset_id)

    try:
        # SQLite hands back the stored value as a plain str; restore the enum.
        targets = compile_targets(
            DatasetKind(dataset.kind), payload.mapping, record.profile_json
        )
    except (MappingError, ParseError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    upload = Path(record.storage_path)
    if not upload.exists():
        raise HTTPException(
            status_code=410,
            detail="The original upload is no longer stored; upload the file again.",
        )

    meta = record.profile_json.get("meta")
    requested_sheet = meta.get("requested_sheet") if isinstance(meta, dict) else None
    try:
        reader = open_table(upload, str(record.source_type), requested_sheet)
    except ParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    next_version = dataset.current_version + 1
    output = None if payload.dry_run else version_path(dataset.id, next_version)
    try:
        outcome = commit_import(reader, targets, output)
    except (MappingError, ParseError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    record.mapping_json = payload.mapping
    record.issues_json = outcome.issues
    record.rows_total = outcome.rows_total
    record.rows_valid = outcome.rows_valid
    record.rows_rejected = outcome.rows_rejected
    record.error_message = outcome.message

    committed = False
    if not payload.dry_run:
        if outcome.rows_valid > 0:
            version = DatasetVersion(
                dataset_id=dataset.id,
                version=next_version,
                row_count=outcome.rows_valid,
                schema_json=[target.as_dict() for target in targets],
                quality_json=outcome.quality,
                checksum=outcome.checksum,
                storage_path=str(output),
                notes=f"Import of {record.filename}",
            )
            db.add(version)
            dataset.current_version = next_version
            dataset.row_count = outcome.rows_valid
            dataset.status = ImportStatus.COMPLETED
            record.status = ImportStatus.COMPLETED
            committed = True
        else:
            record.status = ImportStatus.FAILED
            if output is not None and output.exists():
                remove_upload(output)
        record.finished_at = utcnow()

    if committed:
        log_audit(
            db,
            action="dataset.commit",
            user_id=ctx.user_id,
            workspace_id=ctx.workspace_id,
            entity_type="dataset",
            entity_id=dataset.id,
            details={
                "version": next_version,
                "rows_valid": outcome.rows_valid,
                "rows_rejected": outcome.rows_rejected,
                "score": outcome.quality.get("score"),
            },
            message=f"Version {next_version} of '{dataset.name}' committed",
        )

    db.commit()

    if committed:
        message = (
            f"Version {next_version} committed: {outcome.rows_valid:,} of "
            f"{outcome.rows_total:,} rows imported"
        )
        if outcome.rows_rejected:
            message += f" ({outcome.rows_rejected:,} rejected)"
        result_status = ImportStatus.COMPLETED
    elif payload.dry_run:
        message = (
            f"Dry run only: {outcome.rows_valid:,} of {outcome.rows_total:,} rows would import"
        )
        if outcome.rows_rejected:
            message += f" ({outcome.rows_rejected:,} rejected)"
        result_status = (
            ImportStatus.COMPLETED if outcome.rows_valid > 0 else ImportStatus.FAILED
        )
    else:
        message = outcome.message or "No rows were imported"
        result_status = ImportStatus.FAILED

    return CommitResultOut(
        status=result_status,
        dry_run=payload.dry_run,
        rows_total=outcome.rows_total,
        rows_valid=outcome.rows_valid,
        rows_rejected=outcome.rows_rejected,
        issues=outcome.issues,
        issue_count=outcome.issue_count,
        quality=outcome.quality,
        version=next_version if committed else None,
        checksum=outcome.checksum,
        target_names=outcome.target_names,
        message=message,
    )


# --------------------------------------------------------------------------- #
# Versions and preview
# --------------------------------------------------------------------------- #


@router.get(
    "/{workspace_id}/datasets/{dataset_id}/versions/{version}",
    response_model=VersionDetailOut,
)
def get_version(
    ctx: ReadAccess,
    db: DbSession,
    dataset_id: int,
    version: int,
) -> VersionDetailOut:
    """Schema, checksum and quality report of one immutable version."""
    dataset = _dataset_or_404(db, ctx.workspace_id, dataset_id)
    row = db.scalar(
        select(DatasetVersion).where(
            DatasetVersion.dataset_id == dataset.id, DatasetVersion.version == version
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Version not found")
    return VersionDetailOut(
        id=row.id,
        dataset_id=row.dataset_id,
        version=row.version,
        row_count=row.row_count,
        columns=row.schema_json,
        quality=row.quality_json,
        checksum=row.checksum,
        notes=row.notes,
        created_at=row.created_at,
    )


@router.get("/{workspace_id}/datasets/{dataset_id}/preview", response_model=PreviewOut)
def preview_dataset(
    ctx: ReadAccess,
    db: DbSession,
    dataset_id: int,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    version: int | None = None,
) -> PreviewOut:
    """First rows of a committed version, read back from the stored file."""
    dataset = _dataset_or_404(db, ctx.workspace_id, dataset_id)
    target = version if version is not None else dataset.current_version
    if target < 1:
        raise HTTPException(
            status_code=409,
            detail="This dataset has no committed version yet - validate and commit an import first",
        )

    row = db.scalar(
        select(DatasetVersion).where(
            DatasetVersion.dataset_id == dataset.id, DatasetVersion.version == target
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Version not found")

    path = Path(row.storage_path)
    if not path.exists():
        raise HTTPException(status_code=410, detail="The stored version file is missing")

    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        if header is None:
            raise HTTPException(status_code=410, detail="The stored version file is empty")
        rows: list[list[str | None]] = [
            [(value if value != "" else None) for value in row_values]
            for _, row_values in zip(range(limit), reader, strict=False)
        ]

    return PreviewOut(
        columns=header,
        rows=rows,
        total_rows=row.row_count,
        version=target,
    )
