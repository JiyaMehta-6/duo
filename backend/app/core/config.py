"""Environment-based application configuration.

All configuration is read from environment variables (optionally via a `.env`
file at the repository root). Secrets are never hardcoded in source.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> repo root is three levels up.
REPO_ROOT = Path(__file__).resolve().parents[3]

# Ensure the default SQLite directory exists before any engine is created.
DATA_DIR = REPO_ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    """Runtime settings, overridable through `DUO_*` environment variables."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_prefix="DUO_",
        extra="ignore",
    )

    app_name: str = "DUO API"
    environment: str = "development"  # development | test | production
    debug: bool = True

    # Security
    secret_key: str = "dev-only-secret-change-me"
    access_token_expire_minutes: int = 30

    # Database - SQLite by default (zero-cost, local). PostgreSQL can be set
    # through DUO_DATABASE_URL for deployment.
    database_url: str = f"sqlite:///{DATA_DIR / 'duo.db'}"

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    """Return a cached settings instance."""
    return Settings()


settings = get_settings()
