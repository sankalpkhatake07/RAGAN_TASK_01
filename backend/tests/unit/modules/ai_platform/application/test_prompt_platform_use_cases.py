"""Unit tests for Milestone 10's new Prompt Management Platform use
cases (update/delete template, approve/reject/rollback, preview/diff/
history), against in-memory fakes."""

from uuid import uuid4

import pytest

from app.modules.ai_platform.application.dtos import (
    ApprovePromptVersionRequest,
    DeletePromptTemplateRequest,
    DiffPromptVersionsRequest,
    GetPromptHistoryRequest,
    PreviewPromptVersionRequest,
    PromotePromptVersionRequest,
    RegisterPromptTemplateRequest,
    RegisterPromptVersionRequest,
    RejectPromptVersionRequest,
    RollbackPromptVersionRequest,
    UpdatePromptTemplateRequest,
    VariableSpec,
)
from app.modules.ai_platform.application.use_cases.prompt_approval_use_cases import (
    ApprovePromptVersionUseCase,
    RejectPromptVersionUseCase,
    RollbackPromptVersionUseCase,
)
from app.modules.ai_platform.application.use_cases.prompt_preview_use_cases import (
    DiffPromptVersionsUseCase,
    GetPromptHistoryUseCase,
    PreviewPromptVersionUseCase,
)
from app.modules.ai_platform.application.use_cases.prompt_use_cases import (
    DeletePromptTemplateUseCase,
    PromotePromptVersionUseCase,
    RegisterPromptTemplateUseCase,
    RegisterPromptVersionUseCase,
    UpdatePromptTemplateUseCase,
)
from app.modules.ai_platform.domain.enums import PromptCategory, RolloutStatus
from app.modules.ai_platform.domain.exceptions import (
    PromptTemplateInUseError,
    PromptTemplateNotFoundError,
    PromptVersionAlreadyDecidedError,
    PromptVersionNotApprovedError,
    PromptVersionNotFoundError,
    PromptVersionNotRollbackableError,
    UndeclaredTemplateVariableError,
)
from tests.unit.modules.ai_platform.application.fakes import FakeAIPlatformUnitOfWork


async def _register_template(uow: FakeAIPlatformUnitOfWork):
    return await RegisterPromptTemplateUseCase(uow).execute(
        RegisterPromptTemplateRequest(actor_id=uuid4(), key="rag_grounding", description="x")
    )


async def _register_version(
    uow: FakeAIPlatformUnitOfWork, template_id, label="v1", body="Hi {{ name }}"
):
    return await RegisterPromptVersionUseCase(uow).execute(
        RegisterPromptVersionRequest(
            actor_id=uuid4(),
            template_id=template_id,
            version_label=label,
            body=body,
            variables=(VariableSpec(name="name"),),
        )
    )


async def test_register_prompt_version_rejects_undeclared_variable() -> None:
    uow = FakeAIPlatformUnitOfWork()
    template = await _register_template(uow)
    with pytest.raises(UndeclaredTemplateVariableError):
        await RegisterPromptVersionUseCase(uow).execute(
            RegisterPromptVersionRequest(
                actor_id=uuid4(),
                template_id=template.id,
                version_label="v1",
                body="Hi {{ name }}, {{ typo }}",
                variables=(VariableSpec(name="name"),),
            )
        )


async def test_update_prompt_template_changes_description_and_category() -> None:
    uow = FakeAIPlatformUnitOfWork()
    template = await _register_template(uow)

    result = await UpdatePromptTemplateUseCase(uow).execute(
        UpdatePromptTemplateRequest(
            actor_id=uuid4(),
            template_id=template.id,
            description="new description",
            category=PromptCategory.SUMMARIZATION,
        )
    )
    assert result.description == "new description"
    assert result.category == PromptCategory.SUMMARIZATION


async def test_update_prompt_template_requires_existing_template() -> None:
    uow = FakeAIPlatformUnitOfWork()
    with pytest.raises(PromptTemplateNotFoundError):
        await UpdatePromptTemplateUseCase(uow).execute(
            UpdatePromptTemplateRequest(actor_id=uuid4(), template_id=uuid4())
        )


async def test_delete_prompt_template_succeeds_with_no_active_version() -> None:
    uow = FakeAIPlatformUnitOfWork()
    template = await _register_template(uow)

    await DeletePromptTemplateUseCase(uow).execute(
        DeletePromptTemplateRequest(actor_id=uuid4(), template_id=template.id)
    )
    assert template.id not in uow.prompt_templates.by_id


async def test_delete_prompt_template_rejects_when_active_version_exists() -> None:
    uow = FakeAIPlatformUnitOfWork()
    template = await _register_template(uow)
    version = await _register_version(uow, template.id)
    await PromotePromptVersionUseCase(uow).execute(
        PromotePromptVersionRequest(
            actor_id=uuid4(),
            template_id=template.id,
            version_id=version.id,
            target_status=RolloutStatus.CANARY,
        )
    )
    await ApprovePromptVersionUseCase(uow).execute(
        ApprovePromptVersionRequest(
            actor_id=uuid4(), template_id=template.id, version_id=version.id
        )
    )
    await PromotePromptVersionUseCase(uow).execute(
        PromotePromptVersionRequest(
            actor_id=uuid4(),
            template_id=template.id,
            version_id=version.id,
            target_status=RolloutStatus.ACTIVE,
        )
    )

    with pytest.raises(PromptTemplateInUseError):
        await DeletePromptTemplateUseCase(uow).execute(
            DeletePromptTemplateRequest(actor_id=uuid4(), template_id=template.id)
        )


async def test_approve_prompt_version_sets_approved_fields() -> None:
    uow = FakeAIPlatformUnitOfWork()
    template = await _register_template(uow)
    version = await _register_version(uow, template.id)
    actor_id = uuid4()

    result = await ApprovePromptVersionUseCase(uow).execute(
        ApprovePromptVersionRequest(
            actor_id=actor_id, template_id=template.id, version_id=version.id
        )
    )
    assert result.approval_status.value == "approved"
    assert result.approved_by == actor_id
    assert uow.audit_logs.entries[-1].action == "ai_platform.prompt_version_approved"
    assert uow.prompt_audit_entries.entries[-1].action == "ai_platform.prompt_version_approved"


async def test_approve_prompt_version_twice_raises() -> None:
    uow = FakeAIPlatformUnitOfWork()
    template = await _register_template(uow)
    version = await _register_version(uow, template.id)
    await ApprovePromptVersionUseCase(uow).execute(
        ApprovePromptVersionRequest(
            actor_id=uuid4(), template_id=template.id, version_id=version.id
        )
    )
    with pytest.raises(PromptVersionAlreadyDecidedError):
        await ApprovePromptVersionUseCase(uow).execute(
            ApprovePromptVersionRequest(
                actor_id=uuid4(), template_id=template.id, version_id=version.id
            )
        )


async def test_reject_prompt_version_then_promote_to_active_fails() -> None:
    uow = FakeAIPlatformUnitOfWork()
    template = await _register_template(uow)
    version = await _register_version(uow, template.id)
    await RejectPromptVersionUseCase(uow).execute(
        RejectPromptVersionRequest(actor_id=uuid4(), template_id=template.id, version_id=version.id)
    )
    await PromotePromptVersionUseCase(uow).execute(
        PromotePromptVersionRequest(
            actor_id=uuid4(),
            template_id=template.id,
            version_id=version.id,
            target_status=RolloutStatus.CANARY,
        )
    )
    with pytest.raises(PromptVersionNotApprovedError):
        await PromotePromptVersionUseCase(uow).execute(
            PromotePromptVersionRequest(
                actor_id=uuid4(),
                template_id=template.id,
                version_id=version.id,
                target_status=RolloutStatus.ACTIVE,
            )
        )


async def test_approve_requires_existing_version() -> None:
    uow = FakeAIPlatformUnitOfWork()
    template = await _register_template(uow)
    with pytest.raises(PromptVersionNotFoundError):
        await ApprovePromptVersionUseCase(uow).execute(
            ApprovePromptVersionRequest(
                actor_id=uuid4(), template_id=template.id, version_id=uuid4()
            )
        )


async def _promote_to_active(uow: FakeAIPlatformUnitOfWork, template_id, version_id) -> None:
    await PromotePromptVersionUseCase(uow).execute(
        PromotePromptVersionRequest(
            actor_id=uuid4(),
            template_id=template_id,
            version_id=version_id,
            target_status=RolloutStatus.CANARY,
        )
    )
    await ApprovePromptVersionUseCase(uow).execute(
        ApprovePromptVersionRequest(
            actor_id=uuid4(), template_id=template_id, version_id=version_id
        )
    )
    await PromotePromptVersionUseCase(uow).execute(
        PromotePromptVersionRequest(
            actor_id=uuid4(),
            template_id=template_id,
            version_id=version_id,
            target_status=RolloutStatus.ACTIVE,
        )
    )


async def test_rollback_reactivates_a_deprecated_version() -> None:
    uow = FakeAIPlatformUnitOfWork()
    template = await _register_template(uow)
    version_one = await _register_version(uow, template.id, label="v1")
    version_two = await _register_version(uow, template.id, label="v2")

    await _promote_to_active(uow, template.id, version_one.id)
    await PromotePromptVersionUseCase(uow).execute(
        PromotePromptVersionRequest(
            actor_id=uuid4(),
            template_id=template.id,
            version_id=version_one.id,
            target_status=RolloutStatus.DEPRECATED,
        )
    )
    await _promote_to_active(uow, template.id, version_two.id)

    # Roll back to version_one (now deprecated) — version_two should be
    # deprecated in the same operation.
    result = await RollbackPromptVersionUseCase(uow).execute(
        RollbackPromptVersionRequest(
            actor_id=uuid4(), template_id=template.id, version_id=version_one.id
        )
    )
    assert result.status.value == "active"

    refreshed_two = await uow.prompt_versions.get_by_id(version_two.id)
    assert refreshed_two is not None
    assert refreshed_two.status.value == "deprecated"


async def test_rollback_rejects_non_deprecated_version() -> None:
    uow = FakeAIPlatformUnitOfWork()
    template = await _register_template(uow)
    version = await _register_version(uow, template.id)

    with pytest.raises(PromptVersionNotRollbackableError):
        await RollbackPromptVersionUseCase(uow).execute(
            RollbackPromptVersionRequest(
                actor_id=uuid4(), template_id=template.id, version_id=version.id
            )
        )


async def test_preview_prompt_version_renders_with_supplied_variables() -> None:
    uow = FakeAIPlatformUnitOfWork()
    template = await _register_template(uow)
    version = await _register_version(uow, template.id)

    result = await PreviewPromptVersionUseCase(uow).execute(
        PreviewPromptVersionRequest(
            template_id=template.id, version_id=version.id, variables={"name": "World"}
        )
    )
    assert result.text == "Hi World"
    assert result.missing_required == []


async def test_diff_prompt_versions_returns_unified_diff() -> None:
    uow = FakeAIPlatformUnitOfWork()
    template = await _register_template(uow)
    version_one = await _register_version(uow, template.id, label="v1", body="Hi {{ name }}")
    version_two = await _register_version(uow, template.id, label="v2", body="Hello {{ name }}")

    result = await DiffPromptVersionsUseCase(uow).execute(
        DiffPromptVersionsRequest(
            template_id=template.id, version_id=version_two.id, against_version_id=version_one.id
        )
    )
    assert "-Hi" in result.diff
    assert "+Hello" in result.diff


async def test_get_prompt_history_returns_entries_in_order() -> None:
    uow = FakeAIPlatformUnitOfWork()
    template = await _register_template(uow)
    version = await _register_version(uow, template.id)
    await ApprovePromptVersionUseCase(uow).execute(
        ApprovePromptVersionRequest(
            actor_id=uuid4(), template_id=template.id, version_id=version.id
        )
    )

    entries = await GetPromptHistoryUseCase(uow).execute(
        GetPromptHistoryRequest(template_id=template.id)
    )
    assert len(entries) == 1
    assert entries[0].action == "ai_platform.prompt_version_approved"
