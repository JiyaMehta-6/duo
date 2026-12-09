"""Environment-based application configuration.

All configuration is read from environment variables (optionally via a `.env`
file at the repository root). Secrets are never hardcoded in source.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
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
    # Development default only - MUST be overridden with a random value in
    # production (>= 32 chars for HS256). See .env.example.
    secret_key: str = "dev-only-secret-change-me-0123456789-abcdefghijklmnop"
    access_token_expire_minutes: int = 30

    # Database - SQLite by default (zero-cost, local). PostgreSQL can be set
    # through DUO_DATABASE_URL for deployment.
    database_url: str = f"sqlite:///{DATA_DIR / 'duo.db'}"

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Data Studio storage and limits. Defaults live under the repo's `data/`
    # directory; tests point both at a temp directory so nothing is written
    # into the developer's tree.
    imports_dir: str = str(DATA_DIR / "imports")
    datasets_dir: str = str(DATA_DIR / "generated" / "datasets")
    max_upload_mb: int = 25
    max_import_rows: int = 100_000

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def imports_path(self) -> Path:
        return Path(self.imports_dir)

    @property
    def datasets_path(self) -> Path:
        return Path(self.datasets_dir)

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @model_validator(mode="after")
    def _refuse_unsafe_production_settings(self) -> Settings:
        """Fail fast instead of shipping a guessable token secret."""
        if not self.is_production:
            return self
        if self.secret_key == type(self).model_fields["secret_key"].default:
            raise ValueError(
                "DUO_SECRET_KEY still holds the development default; "
                "generate one with: python -c \"import secrets; print(secrets.token_urlsafe(48))\""
            )
        if len(self.secret_key) < 32:
            raise ValueError("DUO_SECRET_KEY must be at least 32 characters in production")
        if self.debug:
            raise ValueError("DUO_DEBUG must be false in production")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return a cached settings instance."""
    return Settings()


settings = get_settings()
