"""Configuration safety: production must never run with development defaults."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings

# Mirrors the documented development default in app/core/config.py.
DEV_DEFAULT = "dev-only-secret-change-me-0123456789-abcdefghijklmnop"


def test_development_allows_the_documented_default() -> None:
    settings = Settings(environment="development", secret_key=DEV_DEFAULT, debug=True)
    assert settings.is_production is False


def test_production_rejects_the_development_secret() -> None:
    with pytest.raises(ValidationError, match="development default"):
        Settings(environment="production", secret_key=DEV_DEFAULT, debug=False)


def test_production_rejects_short_secrets() -> None:
    with pytest.raises(ValidationError, match="at least 32"):
        Settings(environment="production", secret_key="too-short", debug=False)


def test_production_rejects_debug_mode() -> None:
    with pytest.raises(ValidationError, match="DUO_DEBUG"):
        Settings(environment="production", secret_key="y" * 48, debug=True)


def test_production_accepts_a_properly_configured_secret() -> None:
    settings = Settings(environment="production", secret_key="y" * 48, debug=False)
    assert settings.is_production is True
    assert len(settings.secret_key) >= 32
