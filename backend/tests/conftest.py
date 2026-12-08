"""Shared pytest fixtures.

Sets an isolated test database *before* the application is imported so tests
never touch the developer's local `data/duo.db`.
"""

from __future__ import annotations

import os
from pathlib import Path
from tempfile import gettempdir

TEST_DB = Path(gettempdir()) / "duo_pytest.db"
if TEST_DB.exists():
    TEST_DB.unlink()

os.environ["DUO_DATABASE_URL"] = f"sqlite:///{TEST_DB}"
os.environ["DUO_ENVIRONMENT"] = "test"
os.environ["DUO_DEBUG"] = "false"
