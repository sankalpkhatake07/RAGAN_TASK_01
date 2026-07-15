"""End-to-end Dead Letter Queue admin API tests against the real HTTP API
and a real Postgres — no mocks (CODING_STANDARDS.md §8).
"""

from app.core.config import get_settings
from app.infrastructure.db.session import create_engine, create_session_factory
from app.modules.background_jobs.application.dtos import RecordDeadLetterRequest
from app.modules.background_jobs.application.use_cases.dead_letter_use_cases import (
    RecordDeadLetterUseCase,
)
from app.modules.background_jobs.infrastructure.unit_of_work import BackgroundJobsUnitOfWork


async def test_dlq_endpoints_require_permission(app_client) -> None:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "dlq-student@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Student",
        },
    )
    login = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "dlq-student@example.com", "password": "a-very-secure-password-123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    response = await app_client.get("/api/v1/admin/dlq", headers=headers)
    assert response.status_code == 403


async def test_list_dead_letters_is_empty_for_fresh_database(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    response = await app_client.get("/api/v1/admin/dlq", headers=platform_admin_headers)
    assert response.status_code == 200
    assert response.json()["data"] == []


async def test_replay_unknown_dead_letter_returns_404(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    response = await app_client.post(
        "/api/v1/admin/dlq/11111111-1111-1111-1111-111111111111/replay",
        headers=platform_admin_headers,
    )
    assert response.status_code == 404


async def test_list_then_replay_dead_letter_end_to_end(
    app_client,
    platform_admin_headers,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    uow = BackgroundJobsUnitOfWork(session_factory)
    seeded = await RecordDeadLetterUseCase(uow).execute(
        RecordDeadLetterRequest(
            task_name="memory.expire_stale",
            payload={"foo": "bar"},
            error_message="boom",
            retry_count=3,
        )
    )
    await engine.dispose()

    list_response = await app_client.get("/api/v1/admin/dlq", headers=platform_admin_headers)
    assert list_response.status_code == 200
    assert any(entry["id"] == str(seeded.id) for entry in list_response.json()["data"])

    replay_response = await app_client.post(
        f"/api/v1/admin/dlq/{seeded.id}/replay", headers=platform_admin_headers
    )
    assert replay_response.status_code == 200
    assert replay_response.json()["data"]["status"] == "replayed"
