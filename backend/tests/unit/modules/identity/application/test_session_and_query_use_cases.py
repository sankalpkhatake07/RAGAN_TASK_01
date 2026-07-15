"""Unit tests for session-management and current-user query use cases."""

from uuid import uuid4

import pytest

from app.core.config import Settings
from app.modules.identity.application.dtos import ListSessionsRequest, RevokeSessionRequest
from app.modules.identity.application.use_cases.query_use_cases import GetCurrentUserUseCase
from app.modules.identity.application.use_cases.session_use_cases import (
    ListSessionsUseCase,
    RevokeSessionUseCase,
)
from app.modules.identity.domain.entities import Session, User
from app.modules.identity.domain.exceptions import SessionNotFoundError, UserNotFoundError
from tests.unit.modules.identity.application.fakes import (
    FakeIdentityUnitOfWork,
    FakeSessionRevocationCache,
)


async def test_list_sessions_marks_the_current_session() -> None:
    uow = FakeIdentityUnitOfWork()
    user = User(email="jane@example.com", display_name="Jane")
    current = Session(user_id=user.id)
    other = Session(user_id=user.id)
    uow.sessions.by_id[current.id] = current
    uow.sessions.by_id[other.id] = other

    use_case = ListSessionsUseCase(uow)
    result = await use_case.execute(
        ListSessionsRequest(user_id=user.id, current_session_id=current.id)
    )

    assert len(result) == 2
    current_flags = {s.id: s.is_current for s in result}
    assert current_flags[current.id] is True
    assert current_flags[other.id] is False


async def test_list_sessions_excludes_revoked_sessions() -> None:
    uow = FakeIdentityUnitOfWork()
    user = User(email="jane@example.com", display_name="Jane")
    active = Session(user_id=user.id)
    revoked = Session(user_id=user.id)
    revoked.revoke()
    uow.sessions.by_id[active.id] = active
    uow.sessions.by_id[revoked.id] = revoked

    use_case = ListSessionsUseCase(uow)
    result = await use_case.execute(
        ListSessionsRequest(user_id=user.id, current_session_id=active.id)
    )

    assert [s.id for s in result] == [active.id]


async def test_revoke_session_revokes_and_denies(settings: Settings) -> None:
    uow = FakeIdentityUnitOfWork()
    user = User(email="jane@example.com", display_name="Jane")
    session = Session(user_id=user.id)
    uow.sessions.by_id[session.id] = session
    session_cache = FakeSessionRevocationCache()

    use_case = RevokeSessionUseCase(uow, session_cache, settings)
    await use_case.execute(RevokeSessionRequest(user_id=user.id, session_id=session.id))

    assert session.is_revoked is True
    assert session.id in session_cache.denied


async def test_revoke_session_rejects_a_session_owned_by_someone_else(
    settings: Settings,
) -> None:
    uow = FakeIdentityUnitOfWork()
    owner = User(email="owner@example.com", display_name="Owner")
    attacker = User(email="attacker@example.com", display_name="Attacker")
    session = Session(user_id=owner.id)
    uow.sessions.by_id[session.id] = session

    use_case = RevokeSessionUseCase(uow, FakeSessionRevocationCache(), settings)
    with pytest.raises(SessionNotFoundError):
        await use_case.execute(RevokeSessionRequest(user_id=attacker.id, session_id=session.id))


async def test_revoke_session_raises_for_unknown_session(settings: Settings) -> None:
    uow = FakeIdentityUnitOfWork()
    use_case = RevokeSessionUseCase(uow, FakeSessionRevocationCache(), settings)

    with pytest.raises(SessionNotFoundError):
        await use_case.execute(RevokeSessionRequest(user_id=uuid4(), session_id=uuid4()))


async def test_get_current_user_returns_resolved_permissions() -> None:
    uow = FakeIdentityUnitOfWork()
    user = User(
        email="jane@example.com", display_name="Jane", role_names=frozenset({"platform_admin"})
    )
    uow.users.by_id[user.id] = user

    use_case = GetCurrentUserUseCase(uow)
    result = await use_case.execute(user.id)

    assert result.email == "jane@example.com"
    assert "iam:roles:manage" in result.permissions


async def test_get_current_user_raises_for_unknown_user() -> None:
    uow = FakeIdentityUnitOfWork()
    use_case = GetCurrentUserUseCase(uow)

    with pytest.raises(UserNotFoundError):
        await use_case.execute(uuid4())
