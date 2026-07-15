"""Integration test for the async SQLAlchemy connection layer against a real Postgres."""

from sqlalchemy import text

from app.core.config import get_settings
from app.infrastructure.db.session import create_engine, create_session_factory


async def test_engine_connects_and_executes_a_query(_configured_settings: None) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    async with session_factory() as session:
        result = await session.execute(text("SELECT 1"))
        assert result.scalar_one() == 1

    await engine.dispose()
