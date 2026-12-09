"""Data Studio ingestion: store uploads, profile them, commit dataset versions.

The pipeline is deliberately two-phase:

1. **Profile** (on upload) - parse the file, infer column types from a sample,
   keep a preview and a suggested mapping. Nothing is written to the dataset.
2. **Commit** (on demand) - re-read the file, apply the user's mapping, coerce
   every value, reject rows that fail, and write an immutable version file.

Both phases stream rows, so memory is bounded by the sample rather than by the
size of the upload.
"""

from __future__ import annotations

import csv
import hashlib
import shutil
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from app.core.config import settings
from app.models.enums import DatasetKind
from app.services.fields import suggest_mapping
from app.services.inference import ColumnProfile, infer_column
from app.services.parsing import ParseError, TableReader, detect_source_type, open_table
from app.services.parsing.base import PREVIEW_ROWS, SAMPLE_ROWS
from app.services.quality import (
    MAX_STORED_ISSUES,
    MappingError,
    QualityAccumulator,
    TargetColumn,
    build_targets,
    validate_row,
)


@dataclass(frozen=True)
class ImportProfile:
    """Everything the mapping screen needs, computed once at upload time."""

    columns: list[dict[str, object]]
    preview: list[list[str | None]]
    total_rows: int
    meta: dict[str, object]
    suggested_mapping: dict[str, str]
    sample_size: int

    def as_dict(self) -> dict[str, object]:
        return {
            "columns": self.columns,
            "preview": self.preview,
            "total_rows": self.total_rows,
            "meta": self.meta,
            "suggested_mapping": self.suggested_mapping,
            "sample_size": self.sample_size,
        }


@dataclass(frozen=True)
class CommitOutcome:
    """Result of committing one import into a new dataset version."""

    rows_total: int
    rows_valid: int
    rows_rejected: int
    issues: list[dict[str, object]]
    issue_count: int
    quality: dict[str, object]
    checksum: str
    target_names: list[str]
    message: str


def save_upload(workspace_id: int, filename: str, data: bytes) -> tuple[Path, str]:
    """Persist an uploaded file under `data/imports/<workspace>/`.

    Returns `(stored_path, source_type)`. The stored name is a random hex so a
    hostile file name can never escape the directory; the original name is
    kept separately on the import record.
    """
    if not data:
        raise ParseError("The uploaded file is empty.")
    if len(data) > settings.max_upload_bytes:
        raise ParseError(
            f"The file is {len(data) / 1024 / 1024:.1f} MB; the limit is "
            f"{settings.max_upload_mb} MB."
        )

    source_type = detect_source_type(filename)
    directory = settings.imports_path / str(workspace_id)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{uuid4().hex}{Path(filename).suffix.lower()}"
    path.write_bytes(data)
    return path, source_type


def profile_upload(
    path: Path,
    source_type: str,
    kind: DatasetKind,
    sheet: str | int | None = None,
) -> ImportProfile:
    """Parse a stored upload and describe it without modifying anything."""
    reader = open_table(path, source_type, sheet)

    sample: list[list[str | None]] = []
    total = 0
    for row in reader.iter_rows():
        total += 1
        if len(sample) < SAMPLE_ROWS:
            sample.append(row)
        if total > settings.max_import_rows:
            limit = f"{settings.max_import_rows:,}"
            raise ParseError(f"The file has more than {limit} rows; the limit is {limit} rows.")

    if total == 0 or not sample:
        raise ParseError("The file has a header row but no data rows.")

    columns: list[ColumnProfile] = [
        infer_column(name, list(values))
        for name, values in zip(reader.columns, zip(*sample, strict=True), strict=True)
    ]

    meta = dict(reader.meta)
    # Remember how the sheet was chosen so a later commit re-opens the same one.
    meta["requested_sheet"] = sheet

    return ImportProfile(
        columns=[column.as_dict() for column in columns],
        preview=sample[:PREVIEW_ROWS],
        total_rows=total,
        meta=meta,
        suggested_mapping=suggest_mapping(kind, reader.columns),
        sample_size=len(sample),
    )


def compile_targets(
    kind: DatasetKind, mapping: dict[str, str], profile: dict[str, object]
) -> list[TargetColumn]:
    """Rebuild typed target columns from the stored profile (mapping validation)."""
    raw_columns = profile.get("columns")
    if not isinstance(raw_columns, list):
        raise ParseError("This import has no stored profile; upload the file again.")

    profiles: dict[str, ColumnProfile] = {}
    for entry in raw_columns:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        if not isinstance(name, str):
            continue
        raw_samples = entry.get("sample_values")
        samples = (
            [str(value) for value in raw_samples] if isinstance(raw_samples, list) else []
        )
        profiles[name] = ColumnProfile(
            name=name,
            inferred_type=str(entry.get("inferred_type", "string")),
            nullable=bool(entry.get("nullable", True)),
            null_count=int(entry.get("null_count", 0)),
            distinct_count=int(entry.get("distinct_count", 0)),
            sample_size=int(entry.get("sample_size", 0)),
            matched_ratio=float(entry.get("matched_ratio", 1.0)),
            sample_values=samples,
        )
    return build_targets(kind, mapping, profiles)


def commit_import(
    reader: TableReader,
    targets: list[TargetColumn],
    output_path: Path | None,
) -> CommitOutcome:
    """Validate every row, optionally write the version file, compute a checksum.

    `output_path=None` runs a dry run: identical validation and statistics,
    nothing written to disk and no checksum.
    """
    # The source row carries every column of the file; the dataset only keeps
    # the mapped ones, so project each row onto the target columns first.
    # Checked before the output file is opened so a failure leaves nothing behind.
    index_of = {name: i for i, name in enumerate(reader.columns)}
    missing = [target.source for target in targets if target.source not in index_of]
    if missing:
        raise MappingError(
            f"The stored file no longer contains column(s): {', '.join(sorted(missing))}."
        )
    positions = [index_of[target.source] for target in targets]

    stream = None
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        stream = output_path.open("w", encoding="utf-8", newline="")

    accumulator = QualityAccumulator(targets)
    stored_issues: list[dict[str, object]] = []
    issue_count = 0

    try:
        writer = csv.writer(stream) if stream is not None else None
        if writer is not None:
            writer.writerow([target.name for target in targets])
        # Row 1 of the file is the header, so the first data row is row 2.
        for file_row, raw in enumerate(reader.iter_rows(), start=2):
            projected = [
                raw[position] if position < len(raw) else None for position in positions
            ]
            result = validate_row(projected, targets)
            accumulator.add(result)
            if result.issues:
                issue_count += len(result.issues)
                for issue in result.issues:
                    if len(stored_issues) < MAX_STORED_ISSUES:
                        stored_issues.append({"row": file_row, **issue})
            if writer is not None and result.valid:
                writer.writerow(["" if value is None else value for value in result.values])
    finally:
        if stream is not None:
            stream.close()

    if accumulator.rows_valid == 0:
        first = stored_issues[0]["message"] if stored_issues else "no issues reported"
        outcome_message = (
            f"None of the {accumulator.rows_total} rows passed validation. First problem: {first}"
        )
    else:
        outcome_message = ""

    return CommitOutcome(
        rows_total=accumulator.rows_total,
        rows_valid=accumulator.rows_valid,
        rows_rejected=accumulator.rows_rejected,
        issues=stored_issues,
        issue_count=issue_count,
        quality=accumulator.report(),
        checksum=_sha256(output_path) if output_path is not None else "",
        target_names=[target.name for target in targets],
        message=outcome_message,
    )


def version_path(dataset_id: int, version: int) -> Path:
    """Storage location of one immutable dataset version."""
    return settings.datasets_path / str(dataset_id) / f"v{version}.csv"


def remove_dataset_files(dataset_id: int) -> None:
    """Delete every stored version of a dataset (best effort)."""
    directory = settings.datasets_path / str(dataset_id)
    if directory.exists():
        shutil.rmtree(directory, ignore_errors=True)


def remove_upload(path: Path) -> None:
    """Delete a stored upload (best effort)."""
    with suppress(OSError):
        path.unlink(missing_ok=True)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


__all__ = [
    "CommitOutcome",
    "ImportProfile",
    "compile_targets",
    "commit_import",
    "profile_upload",
    "remove_dataset_files",
    "remove_upload",
    "save_upload",
    "version_path",
]
