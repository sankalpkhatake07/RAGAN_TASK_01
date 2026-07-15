"""Alembic async migration environment.

Reads the database URL from the same validated `Settings` object the
application uses (CODING_STANDARDS.md §7 — one source of configuration
truth), rather than a separately-maintained `alembic.ini` connection
string.
"""

import asyncio
from logging.config import fileConfig

from sqlalchemy import Connection, pool
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context
from app.core.config import get_settings

# Every business module's ORM models (plus the foundation's own, e.g. the
# shared audit log) are imported here (not used directly in this file)
# purely for their side effect of registering with `Base.metadata`, so
# `target_metadata` below sees every table Alembic needs to know about for
# autogenerate/`alembic check`.
from app.infrastructure.db import audit_log_model  # noqa: F401
from app.infrastructure.db.base import Base
from app.modules.ai_platform.infrastructure import models as ai_platform_models  # noqa: F401
from app.modules.answer_generation.infrastructure import (
    models as answer_generation_models,  # noqa: F401, E501
)
from app.modules.background_jobs.infrastructure import (
    models as background_jobs_models,  # noqa: F401
)
from app.modules.chunking.infrastructure import models as chunking_models  # noqa: F401
from app.modules.curriculum.infrastructure import models as curriculum_models  # noqa: F401
from app.modules.embedding.infrastructure import models as embedding_models  # noqa: F401
from app.modules.feature_flags.infrastructure import models as feature_flags_models  # noqa: F401
from app.modules.identity.infrastructure import models as identity_models  # noqa: F401
from app.modules.knowledge_base.infrastructure import models as knowledge_base_models  # noqa: F401
from app.modules.llm_gateway.infrastructure import models as llm_gateway_models  # noqa: F401
from app.modules.memory.infrastructure import models as memory_models  # noqa: F401
from app.modules.notifications.infrastructure import models as notifications_models  # noqa: F401
from app.modules.ocr.infrastructure import models as ocr_models  # noqa: F401
from app.modules.questions.infrastructure import models as questions_models  # noqa: F401
from app.modules.retrieval.infrastructure import models as retrieval_models  # noqa: F401
from app.modules.workflow.infrastructure import models as workflow_models  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

settings = get_settings()
config.set_main_option("sqlalchemy.url", str(settings.database_url))


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (emits SQL without a live DB connection)."""

    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """Run migrations in 'online' mode against a live async connection."""

    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
