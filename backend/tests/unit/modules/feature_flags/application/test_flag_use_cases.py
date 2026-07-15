"""Unit tests for Feature Flag admin use cases against in-memory fakes."""

from uuid import uuid4

import pytest

from app.modules.feature_flags.application.dtos import (
    RemoveFlagAssignmentRequest,
    SetFlagAssignmentRequest,
    UpsertFeatureFlagRequest,
)
from app.modules.feature_flags.application.use_cases.flag_use_cases import (
    GetFeatureFlagUseCase,
    ListFeatureFlagsUseCase,
    RemoveFlagAssignmentUseCase,
    SetFlagAssignmentUseCase,
    UpsertFeatureFlagUseCase,
)
from app.modules.feature_flags.domain.exceptions import FeatureFlagNotFoundError
from tests.unit.modules.feature_flags.application.fakes import (
    FakeFeatureFlagPort,
    FakeFeatureFlagsUnitOfWork,
)


async def test_upsert_creates_a_new_flag_and_invalidates_cache() -> None:
    uow = FakeFeatureFlagsUnitOfWork()
    port = FakeFeatureFlagPort()

    result = await UpsertFeatureFlagUseCase(uow, port).execute(
        UpsertFeatureFlagRequest(
            actor_id=uuid4(), key="rag.reranker_v2", description="x", default_enabled=True
        )
    )

    assert result.key == "rag.reranker_v2"
    assert result.default_enabled is True
    assert uow.committed is True
    assert uow.audit_logs.entries[0].action == "feature_flags.flag_created"
    assert port.invalidated_keys == ["rag.reranker_v2"]


async def test_upsert_updates_an_existing_flag_idempotently() -> None:
    uow = FakeFeatureFlagsUnitOfWork()
    port = FakeFeatureFlagPort()
    use_case = UpsertFeatureFlagUseCase(uow, port)

    await use_case.execute(
        UpsertFeatureFlagRequest(
            actor_id=uuid4(), key="rag.reranker_v2", description="first", default_enabled=False
        )
    )
    result = await use_case.execute(
        UpsertFeatureFlagRequest(
            actor_id=uuid4(), key="rag.reranker_v2", description="second", default_enabled=True
        )
    )

    all_flags = await ListFeatureFlagsUseCase(uow).execute(None)
    assert len(all_flags) == 1
    assert result.description == "second"
    assert result.default_enabled is True
    assert uow.audit_logs.entries[-1].action == "feature_flags.flag_updated"
    assert port.invalidated_keys == ["rag.reranker_v2", "rag.reranker_v2"]


async def test_set_flag_assignment_requires_existing_flag() -> None:
    uow = FakeFeatureFlagsUnitOfWork()
    port = FakeFeatureFlagPort()

    with pytest.raises(FeatureFlagNotFoundError):
        await SetFlagAssignmentUseCase(uow, port).execute(
            SetFlagAssignmentRequest(
                actor_id=uuid4(), key="unknown", targeting_key="user-1", enabled=True
            )
        )


async def test_set_flag_assignment_adds_override_and_invalidates_cache() -> None:
    uow = FakeFeatureFlagsUnitOfWork()
    port = FakeFeatureFlagPort()
    await UpsertFeatureFlagUseCase(uow, port).execute(
        UpsertFeatureFlagRequest(actor_id=uuid4(), key="rag.reranker_v2", description="x")
    )

    result = await SetFlagAssignmentUseCase(uow, port).execute(
        SetFlagAssignmentRequest(
            actor_id=uuid4(), key="rag.reranker_v2", targeting_key="user-1", enabled=True
        )
    )

    assert len(result.assignments) == 1
    assert result.assignments[0].targeting_key == "user-1"
    assert result.assignments[0].enabled is True
    assert uow.audit_logs.entries[-1].action == "feature_flags.assignment_set"
    assert port.invalidated_keys[-1] == "rag.reranker_v2"


async def test_remove_flag_assignment_requires_existing_flag() -> None:
    uow = FakeFeatureFlagsUnitOfWork()
    port = FakeFeatureFlagPort()

    with pytest.raises(FeatureFlagNotFoundError):
        await RemoveFlagAssignmentUseCase(uow, port).execute(
            RemoveFlagAssignmentRequest(actor_id=uuid4(), key="unknown", targeting_key="user-1")
        )


async def test_remove_flag_assignment_clears_override() -> None:
    uow = FakeFeatureFlagsUnitOfWork()
    port = FakeFeatureFlagPort()
    await UpsertFeatureFlagUseCase(uow, port).execute(
        UpsertFeatureFlagRequest(actor_id=uuid4(), key="rag.reranker_v2", description="x")
    )
    await SetFlagAssignmentUseCase(uow, port).execute(
        SetFlagAssignmentRequest(
            actor_id=uuid4(), key="rag.reranker_v2", targeting_key="user-1", enabled=True
        )
    )

    result = await RemoveFlagAssignmentUseCase(uow, port).execute(
        RemoveFlagAssignmentRequest(actor_id=uuid4(), key="rag.reranker_v2", targeting_key="user-1")
    )

    assert result.assignments == []
    assert uow.audit_logs.entries[-1].action == "feature_flags.assignment_removed"


async def test_get_feature_flag_requires_existing_flag() -> None:
    uow = FakeFeatureFlagsUnitOfWork()
    with pytest.raises(FeatureFlagNotFoundError):
        await GetFeatureFlagUseCase(uow).execute("unknown")


async def test_list_feature_flags_returns_every_registered_flag() -> None:
    uow = FakeFeatureFlagsUnitOfWork()
    port = FakeFeatureFlagPort()
    use_case = UpsertFeatureFlagUseCase(uow, port)
    await use_case.execute(UpsertFeatureFlagRequest(actor_id=uuid4(), key="a", description="x"))
    await use_case.execute(UpsertFeatureFlagRequest(actor_id=uuid4(), key="b", description="y"))

    results = await ListFeatureFlagsUseCase(uow).execute(None)
    assert {r.key for r in results} == {"a", "b"}
