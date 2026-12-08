"""Declarative base shared by all ORM models and by Alembic migrations."""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Common declarative base for the DUO schema."""
