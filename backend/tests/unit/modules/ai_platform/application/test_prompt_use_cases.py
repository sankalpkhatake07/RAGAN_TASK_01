"""Unit tests for Prompt Registry use cases against in-memory fakes."""

from uuid import uuid4

import pytest

from app.modules.ai_platform.application.dtos import (
    ApprovePromptVersionRequest,
    PromotePromptVersionRequest,
    RegisterPromptTemplateRequest,
    RegisterPromptVersionRequest,
)
from app.modules.ai_platform.application.use_cases.prompt_approval_use_cases import (
    ApprovePromptVersionUseCase,
)
from app.modules.ai_platform.application.use_cases.prompt_use_cases import (
    ListPromptTemplatesUseCase,
    ListPromptVersionsUseCase,
    PromotePromptVersionUseCase,
    RegisterPromptTemplateUseCase,
    RegisterPromptVersionUseCase,
)
from app.modules.ai_platform.domain.enums import RolloutStatus
from app.modules.ai_platform.domain.exceptions import (
    DuplicatePromptTemplateError,
    DuplicatePromptVersionError,
    PromptTemplateNotFoundError,
    PromptVersionAlreadyActiveError,
    PromptVersionNotFoundError,
)
from tests.unit.modules.ai_platform.application.fakes import FakeAIPlatformUnitOfWork


async def _promote(uow: FakeAIPlatformUnitOfWork, template_id, version_id, target) -> None:
    if target == RolloutStatus.ACTIVE:
        await ApprovePromptVersionUseCase(uow).execute(
            ApprovePromptVersionRequest(
                actor_id=uuid4(), template_id=template_id, version_id=version_id
            )
        )
    await PromotePromptVersionUseCase(uow).execute(
        PromotePromptVersionRequest(
            actor_id=uuid4(), template_id=template_id, version_id=version_id, target_status=target
        )
    )


async def test_register_prompt_template_persists_and_audits() -> None:
    uow = FakeAIPlatformUnitOfWork()
    result = await RegisterPromptTemplateUseCase(uow).execute(
        RegisterPromptTemplateRequest(
            actor_id=uuid4(), key="rag_grounding", description="Grounding template"
        )
    )

    assert result.key == "rag_grounding"
    assert uow.committed is True
    assert uow.audit_logs.entries[0].action == "ai_platform.prompt_template_registered"


async def test_register_prompt_template_rejects_duplicate_key() -> None:
    uow = FakeAIPlatformUnitOfWork()
    request = RegisterPromptTemplateRequest(actor_id=uuid4(), key="rag_grounding", description="x")
    await RegisterPromptTemplateUseCase(uow).execute(request)

    with pytest.raises(DuplicatePromptTemplateError):
        await RegisterPromptTemplateUseCase(uow).execute(request)


async def test_list_prompt_templates_returns_every_registered_template() -> None:
    uow = FakeAIPlatformUnitOfWork()
    register = RegisterPromptTemplateUseCase(uow)
    await register.execute(
        RegisterPromptTemplateRequest(actor_id=uuid4(), key="a", description="x")
    )
    await register.execute(
        RegisterPromptTemplateRequest(actor_id=uuid4(), key="b", description="y")
    )

    results = await ListPromptTemplatesUseCase(uow).execute(None)
    assert {r.key for r in results} == {"a", "b"}


async def test_register_prompt_version_requires_existing_template() -> None:
    uow = FakeAIPlatformUnitOfWork()
    with pytest.raises(PromptTemplateNotFoundError):
        await RegisterPromptVersionUseCase(uow).execute(
            RegisterPromptVersionRequest(
                actor_id=uuid4(), template_id=uuid4(), version_label="v1", body="..."
            )
        )


async def test_register_prompt_version_rejects_duplicate_label() -> None:
    uow = FakeAIPlatformUnitOfWork()
    template = await RegisterPromptTemplateUseCase(uow).execute(
        RegisterPromptTemplateRequest(actor_id=uuid4(), key="rag_grounding", description="x")
    )
    request = RegisterPromptVersionRequest(
        actor_id=uuid4(), template_id=template.id, version_label="v1", body="..."
    )
    await RegisterPromptVersionUseCase(uow).execute(request)

    with pytest.raises(DuplicatePromptVersionError):
        await RegisterPromptVersionUseCase(uow).execute(request)


async def test_list_prompt_versions_requires_existing_template() -> None:
    uow = FakeAIPlatformUnitOfWork()
    with pytest.raises(PromptTemplateNotFoundError):
        await ListPromptVersionsUseCase(uow).execute(uuid4())


async def test_promote_prompt_version_advances_status() -> None:
    uow = FakeAIPlatformUnitOfWork()
    template = await RegisterPromptTemplateUseCase(uow).execute(
        RegisterPromptTemplateRequest(actor_id=uuid4(), key="rag_grounding", description="x")
    )
    version = await RegisterPromptVersionUseCase(uow).execute(
        RegisterPromptVersionRequest(
            actor_id=uuid4(), template_id=template.id, version_label="v1", body="..."
        )
    )

    result = await PromotePromptVersionUseCase(uow).execute(
        PromotePromptVersionRequest(
            actor_id=uuid4(),
            template_id=template.id,
            version_id=version.id,
            target_status=RolloutStatus.CANARY,
        )
    )
    assert result.status == RolloutStatus.CANARY


async def test_promote_prompt_version_requires_existing_version() -> None:
    uow = FakeAIPlatformUnitOfWork()
    template = await RegisterPromptTemplateUseCase(uow).execute(
        RegisterPromptTemplateRequest(actor_id=uuid4(), key="rag_grounding", description="x")
    )
    with pytest.raises(PromptVersionNotFoundError):
        await PromotePromptVersionUseCase(uow).execute(
            PromotePromptVersionRequest(
                actor_id=uuid4(),
                template_id=template.id,
                version_id=uuid4(),
                target_status=RolloutStatus.CANARY,
            )
        )


async def test_promote_prompt_version_rejects_second_active_version_for_same_template() -> None:
    """The asymmetry with model versions: prompt resolution must be
    deterministic, so at most one version per template may be `active`."""

    uow = FakeAIPlatformUnitOfWork()
    template = await RegisterPromptTemplateUseCase(uow).execute(
        RegisterPromptTemplateRequest(actor_id=uuid4(), key="rag_grounding", description="x")
    )
    version_one = await RegisterPromptVersionUseCase(uow).execute(
        RegisterPromptVersionRequest(
            actor_id=uuid4(), template_id=template.id, version_label="v1", body="..."
        )
    )
    version_two = await RegisterPromptVersionUseCase(uow).execute(
        RegisterPromptVersionRequest(
            actor_id=uuid4(), template_id=template.id, version_label="v2", body="..."
        )
    )

    await _promote(uow, template.id, version_one.id, RolloutStatus.CANARY)
    await _promote(uow, template.id, version_one.id, RolloutStatus.ACTIVE)
    await _promote(uow, template.id, version_two.id, RolloutStatus.CANARY)

    with pytest.raises(PromptVersionAlreadyActiveError):
        await _promote(uow, template.id, version_two.id, RolloutStatus.ACTIVE)


async def test_promote_prompt_version_allows_active_after_prior_deprecated() -> None:
    uow = FakeAIPlatformUnitOfWork()
    template = await RegisterPromptTemplateUseCase(uow).execute(
        RegisterPromptTemplateRequest(actor_id=uuid4(), key="rag_grounding", description="x")
    )
    version_one = await RegisterPromptVersionUseCase(uow).execute(
        RegisterPromptVersionRequest(
            actor_id=uuid4(), template_id=template.id, version_label="v1", body="..."
        )
    )
    version_two = await RegisterPromptVersionUseCase(uow).execute(
        RegisterPromptVersionRequest(
            actor_id=uuid4(), template_id=template.id, version_label="v2", body="..."
        )
    )

    await _promote(uow, template.id, version_one.id, RolloutStatus.CANARY)
    await _promote(uow, template.id, version_one.id, RolloutStatus.ACTIVE)
    await _promote(uow, template.id, version_one.id, RolloutStatus.DEPRECATED)
    await _promote(uow, template.id, version_two.id, RolloutStatus.CANARY)
    await ApprovePromptVersionUseCase(uow).execute(
        ApprovePromptVersionRequest(
            actor_id=uuid4(), template_id=template.id, version_id=version_two.id
        )
    )

    result = await PromotePromptVersionUseCase(uow).execute(
        PromotePromptVersionRequest(
            actor_id=uuid4(),
            template_id=template.id,
            version_id=version_two.id,
            target_status=RolloutStatus.ACTIVE,
        )
    )
    assert result.status == RolloutStatus.ACTIVE
