"""Dataset registry: imports, versions and audit metadata (Data Studio)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, WorkspaceScopedMixin, utcnow
from app.models.enums import DatasetKind, ImportSourceType, ImportStatus


class Dataset(Base, TimestampMixin, WorkspaceScopedMixin):
    """A logical dataset registered in the Data Studio."""

    __tablename__ = "datasets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    kind: Mapped[DatasetKind] = mapped_column(
        String(24), nullable=False, default=DatasetKind.CUSTOM
    )
    source_type: Mapped[ImportSourceType] = mapped_column(
        String(16), nullable=False, default=ImportSourceType.CSV
    )
    source_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    status: Mapped[ImportStatus] = mapped_column(
        String(16), nullable=False, default=ImportStatus.PENDING
    )
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    versions: Mapped[list[DatasetVersion]] = relationship(
        back_populates="dataset", cascade="all, delete-orphan", order_by="DatasetVersion.version"
    )


class DatasetVersion(Base):
    """Immutable snapshot of a dataset after each import/transform."""

    __tablename__ = "dataset_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Detected column names/types at import time: [{"name": ..., "type": ...}]
    schema_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    # Data-quality report computed from every row of this version.
    quality_json: Mapped[dict] = mapped_column(
        JSON, nullable=False, default=dict, server_default=text("'{}'")
    )
    checksum: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    dataset: Mapped[Dataset] = relationship(back_populates="versions")


class DataImport(Base, TimestampMixin, WorkspaceScopedMixin):
    """One import attempt, with validation statistics and mapping decisions."""

    __tablename__ = "data_imports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("datasets.id", ondelete="SET NULL"), nullable=True, index=True
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    source_type: Mapped[ImportSourceType] = mapped_column(
        String(16), nullable=False, default=ImportSourceType.CSV
    )
    status: Mapped[ImportStatus] = mapped_column(
        String(16), nullable=False, default=ImportStatus.PENDING
    )
    rows_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_valid: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_rejected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Column mapping decisions: {"client_code": "customer_id", ...}
    mapping_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    # Parse result: detected columns, preview rows, suggested mapping.
    profile_json: Mapped[dict] = mapped_column(
        JSON, nullable=False, default=dict, server_default=text("'{}'")
    )
    # Validation findings: [{"row": 12, "column": "email", "issue": "invalid"}]
    issues_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    # Where the raw upload is kept (provenance for the committed version).
    storage_path: Mapped[str] = mapped_column(
        String(512), nullable=False, default="", server_default=text("''")
    )
    error_message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
