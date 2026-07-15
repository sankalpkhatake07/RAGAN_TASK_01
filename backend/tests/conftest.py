"""Process-wide pytest fixtures.

Sets minimal, valid environment variables before any `app.*` module is
imported, so `app.core.config.get_settings()` (which validates at
construction time, CODING_STANDARDS.md §7) succeeds under test the same
way it would in any real environment — no test-only bypass of validation.
"""

import os
from pathlib import Path

_FIXTURES_DIR = Path(__file__).parent / "fixtures"

os.environ.setdefault("APP_ENV", "local")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("QDRANT_URL", "http://localhost:6333")
os.environ.setdefault("OTEL_ENABLED", "false")
os.environ.setdefault("JWT_PRIVATE_KEY", (_FIXTURES_DIR / "test_private_key.pem").read_text())
os.environ.setdefault("JWT_PUBLIC_KEY", (_FIXTURES_DIR / "test_public_key.pem").read_text())

import pytest  # noqa: E402

from app.core.config import Settings, get_settings  # noqa: E402


@pytest.fixture
def settings() -> Settings:
    """A fresh, validated `Settings` instance for unit tests."""

    get_settings.cache_clear()
    return get_settings()
