"""Integration-test fixtures: real Postgres/Redis/Qdrant via testcontainers.

Per CODING_STANDARDS.md §8, integration tests exercise infrastructure
adapters against real containerized dependencies — never mocks. Containers
are session-scoped so the full suite pays the startup cost once.
"""

from collections.abc import AsyncGenerator, Generator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from testcontainers.core.container import DockerContainer
from testcontainers.core.waiting_utils import wait_for_logs
from testcontainers.postgres import PostgresContainer
from testcontainers.redis import RedisContainer

from app.core.config import get_settings


@pytest.fixture(scope="session")
def postgres_container() -> Generator[PostgresContainer]:
    with PostgresContainer("postgres:16-alpine", driver="asyncpg") as container:
        yield container


@pytest.fixture(scope="session")
def redis_container() -> Generator[RedisContainer]:
    with RedisContainer("redis:7-alpine") as container:
        yield container


@pytest.fixture(scope="session")
def qdrant_container() -> Generator[DockerContainer]:
    container = DockerContainer("qdrant/qdrant:v1.11.5").with_exposed_ports(6333)
    with container:
        wait_for_logs(container, "Qdrant HTTP listening", timeout=30)
        yield container


@pytest.fixture(scope="session")
def _configured_settings(
    postgres_container: PostgresContainer,
    redis_container: RedisContainer,
    qdrant_container: DockerContainer,
) -> None:
    """Point application settings at the ephemeral test containers.

    Session-scoped and executed once, before any app module builds its
    composition root, so every integration test in the session shares one
    set of container endpoints.
    """

    import os

    os.environ["DATABASE_URL"] = postgres_container.get_connection_url()
    os.environ["REDIS_URL"] = (
        f"redis://{redis_container.get_container_host_ip()}:"
        f"{redis_container.get_exposed_port(6379)}/0"
    )
    os.environ["QDRANT_URL"] = (
        f"http://{qdrant_container.get_container_host_ip()}:"
        f"{qdrant_container.get_exposed_port(6333)}"
    )
    get_settings.cache_clear()


@pytest.fixture(scope="session")
def _migrated_database(_configured_settings: None) -> None:
    """Apply every Alembic migration to the ephemeral test Postgres once per
    session, before any test that needs real tables runs.

    Synchronous and session-scoped deliberately: `alembic.command.upgrade`
    drives `alembic/env.py`'s own `asyncio.run(...)` internally, which
    raises if called from inside an already-running event loop — running
    this as a plain sync fixture guarantees no event loop is active yet.
    """

    from alembic import command
    from alembic.config import Config

    alembic_cfg = Config("alembic.ini")
    command.upgrade(alembic_cfg, "head")


@pytest_asyncio.fixture
async def app_client(_migrated_database: None) -> AsyncGenerator[AsyncClient]:
    """An `httpx.AsyncClient` driving the real FastAPI app (with its real lifespan)
    against the ephemeral test containers, with every migration already applied."""

    from app.main import create_app

    app = create_app()
    transport = ASGITransport(app=app)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client


@pytest_asyncio.fixture
async def platform_admin_headers(app_client: AsyncClient) -> dict[str, str]:
    """Register a fresh user, grant `platform_admin` directly at the
    database layer, and return `Authorization` headers for it.

    No bootstrap admin-creation endpoint exists yet (`API_SPEC.md` §2e —
    out of scope, an ops-run task), so this mirrors the same one-off
    database grant `tests/integration/modules/identity/test_auth_flows.py`'s
    `test_platform_admin_can_assign_roles` established, factored out here
    since Milestone 3's AI Platform and Feature Flags integration tests
    both need an authenticated admin principal against the same
    session-scoped Postgres container. The email is randomized per call so
    concurrent/repeated use within one test session never collides on
    `users.email`'s uniqueness constraint.
    """

    from uuid import uuid4

    from sqlalchemy import select

    from app.core.config import get_settings
    from app.infrastructure.db.session import create_engine, create_session_factory
    from app.modules.identity.infrastructure.models import RoleModel, UserModel

    email = f"admin-{uuid4()}@example.com"
    password = "a-very-secure-password-123"
    await app_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": "Admin"},
    )

    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    async with session_factory() as session:
        user = (
            await session.execute(select(UserModel).where(UserModel.email == email))
        ).scalar_one()
        platform_admin_role = (
            await session.execute(select(RoleModel).where(RoleModel.name == "platform_admin"))
        ).scalar_one()
        user.roles.append(platform_admin_role)
        await session.commit()
    await engine.dispose()

    login_response = await app_client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    access_token: str = login_response.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {access_token}"}
