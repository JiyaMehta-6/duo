"""Health-check endpoints used for liveness, readiness and CI verification."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app import __version__
from app.core.config import settings
from app.db import get_db

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Liveness payload."""

    status: str
    service: str
    version: str
    environment: str
    timestamp: datetime


class DatabaseHealthResponse(BaseModel):
    """Readiness payload including database connectivity."""

    status: str
    database: str
    latency_ms: float
    timestamp: datetime


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Return service liveness information."""
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=__version__,
        environment=settings.environment,
        timestamp=datetime.now(UTC),
    )


@router.get("/health/db", response_model=DatabaseHealthResponse)
def database_health(db: Session = Depends(get_db)) -> DatabaseHealthResponse:
    """Verify that the database accepts queries."""
    started = datetime.now(UTC)
    db.execute(text("SELECT 1"))
    latency = (datetime.now(UTC) - started).total_seconds() * 1000
    dialect = engine_dialect(db)
    return DatabaseHealthResponse(
        status="ok",
        database=dialect,
        latency_ms=round(latency, 2),
        timestamp=datetime.now(UTC),
    )


def engine_dialect(db: Session) -> str:
    """Return a short, non-sensitive identifier for the active database engine."""
    bind = db.get_bind()
    engine = bind if isinstance(bind, Engine) else bind.engine
    database = engine.url.database or "unknown"
    # SQLite reports an absolute file path; only the file name is exposed.
    return f"{engine.dialect.name}/{Path(database).name}"
