"""Unit tests for Model Registry use cases against in-memory fakes."""

from decimal import Decimal
from uuid import uuid4

import pytest

from app.modules.ai_platform.application.dtos import (
    PromoteModelVersionRequest,
    RegisterModelRequest,
    RegisterModelVersionRequest,
)
from app.modules.ai_platform.application.use_cases.model_use_cases import (
    ListModelsUseCase,
    ListModelVersionsUseCase,
    PromoteModelVersionUseCase,
    RegisterModelUseCase,
    RegisterModelVersionUseCase,
)
from app.modules.ai_platform.domain.enums import RolloutStatus
from app.modules.ai_platform.domain.exceptions import (
    DuplicateModelError,
    DuplicateModelVersionError,
    ModelNotFoundError,
    ModelVersionNotFoundError,
)
from tests.unit.modules.ai_platform.application.fakes import FakeAIPlatformUnitOfWork


async def test_register_model_persists_and_audits() -> None:
    uow = FakeAIPlatformUnitOfWork()
    use_case = RegisterModelUseCase(uow)

    result = await use_case.execute(
        RegisterModelRequest(
            actor_id=uuid4(), name="gpt-4o", provider="openai", capability_tags=frozenset({"math"})
        )
    )

    assert result.name == "gpt-4o"
    assert uow.committed is True
    assert len(uow.audit_logs.entries) == 1
    assert uow.audit_logs.entries[0].action == "ai_platform.model_registered"


async def test_register_model_rejects_duplicate_name_and_provider() -> None:
    uow = FakeAIPlatformUnitOfWork()
    use_case = RegisterModelUseCase(uow)
    request = RegisterModelRequest(actor_id=uuid4(), name="gpt-4o", provider="openai")

    await use_case.execute(request)

    with pytest.raises(DuplicateModelError):
        await use_case.execute(request)


async def test_list_models_returns_every_registered_model() -> None:
    uow = FakeAIPlatformUnitOfWork()
    register = RegisterModelUseCase(uow)
    await register.execute(RegisterModelRequest(actor_id=uuid4(), name="gpt-4o", provider="openai"))
    await register.execute(
        RegisterModelRequest(actor_id=uuid4(), name="claude", provider="anthropic")
    )

    results = await ListModelsUseCase(uow).execute(None)

    assert {r.name for r in results} == {"gpt-4o", "claude"}


async def test_register_model_version_requires_existing_model() -> None:
    uow = FakeAIPlatformUnitOfWork()
    use_case = RegisterModelVersionUseCase(uow)

    with pytest.raises(ModelNotFoundError):
        await use_case.execute(
            RegisterModelVersionRequest(
                actor_id=uuid4(),
                model_id=uuid4(),
                version_label="v1",
                cost_per_1k_tokens=Decimal("0.01"),
            )
        )


async def test_register_model_version_rejects_duplicate_label() -> None:
    uow = FakeAIPlatformUnitOfWork()
    model = await RegisterModelUseCase(uow).execute(
        RegisterModelRequest(actor_id=uuid4(), name="gpt-4o", provider="openai")
    )
    request = RegisterModelVersionRequest(
        actor_id=uuid4(), model_id=model.id, version_label="v1", cost_per_1k_tokens=Decimal("0.01")
    )
    await RegisterModelVersionUseCase(uow).execute(request)

    with pytest.raises(DuplicateModelVersionError):
        await RegisterModelVersionUseCase(uow).execute(request)


async def test_list_model_versions_requires_existing_model() -> None:
    uow = FakeAIPlatformUnitOfWork()
    with pytest.raises(ModelNotFoundError):
        await ListModelVersionsUseCase(uow).execute(uuid4())


async def test_promote_model_version_advances_status() -> None:
    uow = FakeAIPlatformUnitOfWork()
    model = await RegisterModelUseCase(uow).execute(
        RegisterModelRequest(actor_id=uuid4(), name="gpt-4o", provider="openai")
    )
    version = await RegisterModelVersionUseCase(uow).execute(
        RegisterModelVersionRequest(
            actor_id=uuid4(),
            model_id=model.id,
            version_label="v1",
            cost_per_1k_tokens=Decimal("0.01"),
        )
    )

    result = await PromoteModelVersionUseCase(uow).execute(
        PromoteModelVersionRequest(
            actor_id=uuid4(),
            model_id=model.id,
            version_id=version.id,
            target_status=RolloutStatus.CANARY,
        )
    )

    assert result.status == RolloutStatus.CANARY


async def test_promote_model_version_allows_multiple_active_versions() -> None:
    """Unlike prompt versions, multiple model versions may be `active`
    simultaneously — the Multi-LLM Gateway (Milestone 7) routes/fails over
    across several active providers/models."""

    uow = FakeAIPlatformUnitOfWork()
    model = await RegisterModelUseCase(uow).execute(
        RegisterModelRequest(actor_id=uuid4(), name="gpt-4o", provider="openai")
    )

    version_one = await RegisterModelVersionUseCase(uow).execute(
        RegisterModelVersionRequest(
            actor_id=uuid4(),
            model_id=model.id,
            version_label="v1",
            cost_per_1k_tokens=Decimal("0.01"),
        )
    )
    version_two = await RegisterModelVersionUseCase(uow).execute(
        RegisterModelVersionRequest(
            actor_id=uuid4(),
            model_id=model.id,
            version_label="v2",
            cost_per_1k_tokens=Decimal("0.02"),
        )
    )

    for version_id in (version_one.id, version_two.id):
        await PromoteModelVersionUseCase(uow).execute(
            PromoteModelVersionRequest(
                actor_id=uuid4(),
                model_id=model.id,
                version_id=version_id,
                target_status=RolloutStatus.CANARY,
            )
        )
        await PromoteModelVersionUseCase(uow).execute(
            PromoteModelVersionRequest(
                actor_id=uuid4(),
                model_id=model.id,
                version_id=version_id,
                target_status=RolloutStatus.ACTIVE,
            )
        )

    versions = await ListModelVersionsUseCase(uow).execute(model.id)
    assert {v.status for v in versions} == {RolloutStatus.ACTIVE}


async def test_promote_model_version_requires_existing_version() -> None:
    uow = FakeAIPlatformUnitOfWork()
    model = await RegisterModelUseCase(uow).execute(
        RegisterModelRequest(actor_id=uuid4(), name="gpt-4o", provider="openai")
    )

    with pytest.raises(ModelVersionNotFoundError):
        await PromoteModelVersionUseCase(uow).execute(
            PromoteModelVersionRequest(
                actor_id=uuid4(),
                model_id=model.id,
                version_id=uuid4(),
                target_status=RolloutStatus.CANARY,
            )
        )
