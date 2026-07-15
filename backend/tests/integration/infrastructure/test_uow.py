"""Integration tests for `SqlAlchemyUnitOfWork` against a real Postgres session.

Previously untested (0% coverage per code review) despite being the
transactional-boundary primitive every future write path is expected to
use (`app.api.dependencies.get_db_session` docstring).
"""

from sqlalchemy import text

from app.core.config import get_settings
from app.infrastructure.db.session import create_engine, create_session_factory
from app.infrastructure.db.uow import SqlAlchemyUnitOfWork


async def test_commits_on_clean_exit(_configured_settings: None) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    async with session_factory() as verify_session:
        await verify_session.execute(
            text("CREATE TABLE IF NOT EXISTS uow_test (id serial primary key, value text)")
        )
        await verify_session.commit()

    uow = SqlAlchemyUnitOfWork(session_factory)
    async with uow:
        await uow.session.execute(text("INSERT INTO uow_test (value) VALUES ('committed')"))

    async with session_factory() as verify_session:
        result = await verify_session.execute(
            text("SELECT value FROM uow_test WHERE value = 'committed'")
        )
        assert result.scalar_one() == "committed"

    await engine.dispose()


async def test_rolls_back_on_exception(_configured_settings: None) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    async with session_factory() as verify_session:
        await verify_session.execute(
            text("CREATE TABLE IF NOT EXISTS uow_test (id serial primary key, value text)")
        )
        await verify_session.commit()

    uow = SqlAlchemyUnitOfWork(session_factory)
    try:
        async with uow:
            await uow.session.execute(
                text("INSERT INTO uow_test (value) VALUES ('should_not_persist')")
            )
            raise RuntimeError("simulated failure")
    except RuntimeError:
        pass

    async with session_factory() as verify_session:
        result = await verify_session.execute(
            text("SELECT value FROM uow_test WHERE value = 'should_not_persist'")
        )
        assert result.first() is None

    await engine.dispose()


async def test_session_property_raises_outside_context(_configured_settings: None) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    uow = SqlAlchemyUnitOfWork(session_factory)

    try:
        _ = uow.session
        raised = False
    except RuntimeError:
        raised = True

    assert raised is True
    await engine.dispose()
