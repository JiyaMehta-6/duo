"""Declarative base, shared column helpers and mixins."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

__all__ = ["Base", "TimestampMixin", "WorkspaceScopedMixin", "utcnow"]


def utcnow() -> datetime:
    """Current UTC time as a naive datetime (all DUO timestamps are UTC)."""
    return datetime.now(UTC).replace(tzinfo=None)


class TimestampMixin:
    """created_at / updated_at columns for every table that needs them."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, nullable=False, index=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )


class WorkspaceScopedMixin:
    """Every business record belongs to exactly one workspace.

    This column is the basis of workspace-level data isolation: all queries
    must filter on it, and API dependencies enforce membership.
    """

    workspace_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
