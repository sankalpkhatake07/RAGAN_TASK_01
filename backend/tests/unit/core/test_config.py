"""Unit tests for `app.core.config.Settings`."""

import pytest
from pydantic import ValidationError

from app.core.config import Environment, Settings


def test_settings_loads_from_environment(settings: Settings) -> None:
    assert settings.app_env == Environment.LOCAL
    assert settings.app_name == "study-matrix-backend"
    assert str(settings.database_url).startswith("postgresql+asyncpg://")


def test_settings_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        Settings(
            database_url="postgresql+asyncpg://test:test@localhost:5432/test",  # type: ignore[call-arg]
            redis_url="redis://localhost:6379/0",  # type: ignore[call-arg]
            qdrant_url="http://localhost:6333",  # type: ignore[call-arg]
            unknown_field="unexpected",  # type: ignore[call-arg]
        )


def test_settings_rejects_invalid_log_level() -> None:
    with pytest.raises(ValidationError):
        Settings(
            database_url="postgresql+asyncpg://test:test@localhost:5432/test",  # type: ignore[call-arg]
            redis_url="redis://localhost:6379/0",  # type: ignore[call-arg]
            qdrant_url="http://localhost:6333",  # type: ignore[call-arg]
            log_level="NOT_A_LEVEL",  # type: ignore[call-arg]
        )


def test_settings_normalizes_log_level_case() -> None:
    result = Settings(
        database_url="postgresql+asyncpg://test:test@localhost:5432/test",  # type: ignore[call-arg]
        redis_url="redis://localhost:6379/0",  # type: ignore[call-arg]
        qdrant_url="http://localhost:6333",  # type: ignore[call-arg]
        log_level="debug",  # type: ignore[call-arg]
    )
    assert result.log_level == "DEBUG"


def test_is_production_reflects_environment() -> None:
    result = Settings(
        database_url="postgresql+asyncpg://test:test@localhost:5432/test",  # type: ignore[call-arg]
        redis_url="redis://localhost:6379/0",  # type: ignore[call-arg]
        qdrant_url="http://localhost:6333",  # type: ignore[call-arg]
        app_env=Environment.PRODUCTION,  # type: ignore[call-arg]
    )
    assert result.is_production is True
