"""Async SQLAlchemy engine/session factory.

Configured for PgBouncer transaction-mode compatibility (DATABASE.md §9):
asyncpg's server-side statement caching is disabled by default
(`statement_cache_size=0`) since transaction-mode pooling can hand a
connection's underlying socket to a different client session between
statements, making server-side prepared statements unsafe to cache.
"""

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings


def create_engine(settings: Settings) -> AsyncEngine:
    """Create the process-wide async SQLAlchemy engine from validated settings."""

    return create_async_engine(
        str(settings.database_url),
        echo=settings.database_echo,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
        pool_pre_ping=True,
        connect_args={
            "statement_cache_size": settings.database_statement_cache_size,
            "prepared_statement_cache_size": settings.database_statement_cache_size,
        },
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Create the process-wide async session factory bound to `engine`."""

    return async_sessionmaker(
        bind=engine,
        expire_on_commit=False,
        autoflush=False,
    )
