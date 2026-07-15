"""AI Platform API routes (`API_SPEC.md` §11: `/admin/models`, `/admin/prompts`).

Every handler: parse request via DTO, call exactly one application use
case, map the result to a response DTO (CODING_STANDARDS.md §13) — no
business logic, no direct repository/adapter access here. Every mutating
route requires `Permission.AI_PLATFORM_MANAGE` (approve/reject require
the narrower `Permission.PROMPT_APPROVE` instead), reusing the Identity
module's `require_permission`/`AccessTokenClaims` — the shared,
API-layer-only authorization primitive every module is expected to
consume (CODING_STANDARDS.md §3: not a domain/infrastructure internal).
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.api.schemas.envelope import ResponseEnvelope, ResponseMeta
from app.domain.exceptions import ValidationError
from app.domain.value_objects import CorrelationId
from app.modules.ai_platform.api.dependencies import (
    get_approve_prompt_version_use_case,
    get_delete_prompt_template_use_case,
    get_diff_prompt_versions_use_case,
    get_list_model_versions_use_case,
    get_list_models_use_case,
    get_list_prompt_templates_use_case,
    get_list_prompt_versions_use_case,
    get_preview_prompt_version_use_case,
    get_promote_model_version_use_case,
    get_promote_prompt_version_use_case,
    get_prompt_history_use_case,
    get_register_model_use_case,
    get_register_model_version_use_case,
    get_register_prompt_template_use_case,
    get_register_prompt_version_use_case,
    get_reject_prompt_version_use_case,
    get_rollback_prompt_version_use_case,
    get_update_prompt_template_use_case,
)
from app.modules.ai_platform.api.schemas import (
    DiffPromptVersionsResponseSchema,
    ModelResponseSchema,
    ModelVersionResponseSchema,
    PreviewPromptVersionRequestSchema,
    PreviewPromptVersionResponseSchema,
    PromoteVersionRequestSchema,
    PromptAuditEntryResponseSchema,
    PromptTemplateResponseSchema,
    PromptVersionResponseSchema,
    RegisterModelRequestSchema,
    RegisterModelVersionRequestSchema,
    RegisterPromptTemplateRequestSchema,
    RegisterPromptVersionRequestSchema,
    UpdatePromptTemplateRequestSchema,
    VariableSpecSchema,
)
from app.modules.ai_platform.application.dtos import (
    ApprovePromptVersionRequest,
    DeletePromptTemplateRequest,
    DiffPromptVersionsRequest,
    GetPromptHistoryRequest,
    ModelSummary,
    ModelVersionSummary,
    PreviewPromptVersionRequest,
    PromoteModelVersionRequest,
    PromotePromptVersionRequest,
    PromptTemplateSummary,
    PromptVersionSummary,
    RegisterModelRequest,
    RegisterModelVersionRequest,
    RegisterPromptTemplateRequest,
    RegisterPromptVersionRequest,
    RejectPromptVersionRequest,
    RollbackPromptVersionRequest,
    UpdatePromptTemplateRequest,
    VariableSpec,
)
from app.modules.ai_platform.application.use_cases.model_use_cases import (
    ListModelsUseCase,
    ListModelVersionsUseCase,
    PromoteModelVersionUseCase,
    RegisterModelUseCase,
    RegisterModelVersionUseCase,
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
    ListPromptTemplatesUseCase,
    ListPromptVersionsUseCase,
    PromotePromptVersionUseCase,
    RegisterPromptTemplateUseCase,
    RegisterPromptVersionUseCase,
    UpdatePromptTemplateUseCase,
)
from app.modules.ai_platform.domain.enums import PromptCategory, RolloutStatus
from app.modules.identity.api.dependencies import require_permission
from app.modules.identity.domain.ports.security import AccessTokenClaims
from app.modules.identity.domain.services.permissions import Permission

router = APIRouter(prefix="/admin", tags=["ai-platform-admin"])

_ManagerPrincipalDep = Annotated[
    AccessTokenClaims, Depends(require_permission(Permission.AI_PLATFORM_MANAGE))
]
_ApproverPrincipalDep = Annotated[
    AccessTokenClaims, Depends(require_permission(Permission.PROMPT_APPROVE))
]


def _meta() -> ResponseMeta:
    correlation_id = CorrelationId.new()
    return ResponseMeta(correlation_id=str(correlation_id), request_id=str(correlation_id))


def _parse_rollout_status(raw: str) -> RolloutStatus:
    try:
        return RolloutStatus(raw)
    except ValueError as exc:
        valid = ", ".join(rollout_status.value for rollout_status in RolloutStatus)
        raise ValidationError(f"target_status must be one of: {valid}") from exc


def _parse_prompt_category(raw: str) -> PromptCategory:
    try:
        return PromptCategory(raw)
    except ValueError as exc:
        valid = ", ".join(category.value for category in PromptCategory)
        raise ValidationError(f"category must be one of: {valid}") from exc


def _to_model_schema(result: ModelSummary) -> ModelResponseSchema:
    return ModelResponseSchema(
        id=result.id,
        name=result.name,
        provider=result.provider,
        capability_tags=sorted(result.capability_tags),
        created_at=result.created_at,
    )


def _to_version_schema(result: ModelVersionSummary) -> ModelVersionResponseSchema:
    return ModelVersionResponseSchema(
        id=result.id,
        model_id=result.model_id,
        version_label=result.version_label,
        cost_per_1k_tokens=result.cost_per_1k_tokens,
        status=result.status.value,
        promoted_at=result.promoted_at,
        created_at=result.created_at,
    )


def _to_template_schema(result: PromptTemplateSummary) -> PromptTemplateResponseSchema:
    return PromptTemplateResponseSchema(
        id=result.id,
        key=result.key,
        description=result.description,
        category=result.category.value,
        target_capability_tags=sorted(result.target_capability_tags),
        created_at=result.created_at,
    )


def _to_prompt_version_schema(result: PromptVersionSummary) -> PromptVersionResponseSchema:
    return PromptVersionResponseSchema(
        id=result.id,
        template_id=result.template_id,
        version_label=result.version_label,
        body=result.body,
        variables=[
            VariableSpecSchema(
                name=v.name,
                is_required=v.is_required,
                default_value=v.default_value,
                description=v.description,
            )
            for v in result.variables
        ],
        status=result.status.value,
        promoted_at=result.promoted_at,
        approval_status=result.approval_status.value,
        approved_by=result.approved_by,
        approved_at=result.approved_at,
        created_at=result.created_at,
    )


@router.post(
    "/models",
    response_model=ResponseEnvelope[ModelResponseSchema],
    status_code=status.HTTP_201_CREATED,
)
async def register_model(
    body: RegisterModelRequestSchema,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[RegisterModelUseCase, Depends(get_register_model_use_case)],
) -> ResponseEnvelope[ModelResponseSchema]:
    result = await use_case.execute(
        RegisterModelRequest(
            actor_id=principal.user_id,
            name=body.name,
            provider=body.provider,
            capability_tags=frozenset(body.capability_tags),
        )
    )
    return ResponseEnvelope(data=_to_model_schema(result), meta=_meta())


@router.get("/models", response_model=ResponseEnvelope[list[ModelResponseSchema]])
async def list_models(
    principal: _ManagerPrincipalDep,
    use_case: Annotated[ListModelsUseCase, Depends(get_list_models_use_case)],
) -> ResponseEnvelope[list[ModelResponseSchema]]:
    results = await use_case.execute(None)
    return ResponseEnvelope(data=[_to_model_schema(result) for result in results], meta=_meta())


@router.post(
    "/models/{model_id}/versions",
    response_model=ResponseEnvelope[ModelVersionResponseSchema],
    status_code=status.HTTP_201_CREATED,
)
async def register_model_version(
    model_id: UUID,
    body: RegisterModelVersionRequestSchema,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[RegisterModelVersionUseCase, Depends(get_register_model_version_use_case)],
) -> ResponseEnvelope[ModelVersionResponseSchema]:
    result = await use_case.execute(
        RegisterModelVersionRequest(
            actor_id=principal.user_id,
            model_id=model_id,
            version_label=body.version_label,
            cost_per_1k_tokens=body.cost_per_1k_tokens,
        )
    )
    return ResponseEnvelope(data=_to_version_schema(result), meta=_meta())


@router.get(
    "/models/{model_id}/versions", response_model=ResponseEnvelope[list[ModelVersionResponseSchema]]
)
async def list_model_versions(
    model_id: UUID,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[ListModelVersionsUseCase, Depends(get_list_model_versions_use_case)],
) -> ResponseEnvelope[list[ModelVersionResponseSchema]]:
    results = await use_case.execute(model_id)
    return ResponseEnvelope(data=[_to_version_schema(result) for result in results], meta=_meta())


@router.put(
    "/models/{model_id}/versions/{version_id}/promote",
    response_model=ResponseEnvelope[ModelVersionResponseSchema],
)
async def promote_model_version(
    model_id: UUID,
    version_id: UUID,
    body: PromoteVersionRequestSchema,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[PromoteModelVersionUseCase, Depends(get_promote_model_version_use_case)],
) -> ResponseEnvelope[ModelVersionResponseSchema]:
    result = await use_case.execute(
        PromoteModelVersionRequest(
            actor_id=principal.user_id,
            model_id=model_id,
            version_id=version_id,
            target_status=_parse_rollout_status(body.target_status),
        )
    )
    return ResponseEnvelope(data=_to_version_schema(result), meta=_meta())


@router.post(
    "/prompts",
    response_model=ResponseEnvelope[PromptTemplateResponseSchema],
    status_code=status.HTTP_201_CREATED,
)
async def register_prompt_template(
    body: RegisterPromptTemplateRequestSchema,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[
        RegisterPromptTemplateUseCase, Depends(get_register_prompt_template_use_case)
    ],
) -> ResponseEnvelope[PromptTemplateResponseSchema]:
    result = await use_case.execute(
        RegisterPromptTemplateRequest(
            actor_id=principal.user_id,
            key=body.key,
            description=body.description,
            category=_parse_prompt_category(body.category),
            target_capability_tags=frozenset(body.target_capability_tags),
        )
    )
    return ResponseEnvelope(data=_to_template_schema(result), meta=_meta())


@router.get("/prompts", response_model=ResponseEnvelope[list[PromptTemplateResponseSchema]])
async def list_prompt_templates(
    principal: _ManagerPrincipalDep,
    use_case: Annotated[ListPromptTemplatesUseCase, Depends(get_list_prompt_templates_use_case)],
) -> ResponseEnvelope[list[PromptTemplateResponseSchema]]:
    results = await use_case.execute(None)
    return ResponseEnvelope(data=[_to_template_schema(result) for result in results], meta=_meta())


@router.put("/prompts/{template_id}", response_model=ResponseEnvelope[PromptTemplateResponseSchema])
async def update_prompt_template(
    template_id: UUID,
    body: UpdatePromptTemplateRequestSchema,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[UpdatePromptTemplateUseCase, Depends(get_update_prompt_template_use_case)],
) -> ResponseEnvelope[PromptTemplateResponseSchema]:
    result = await use_case.execute(
        UpdatePromptTemplateRequest(
            actor_id=principal.user_id,
            template_id=template_id,
            description=body.description,
            category=_parse_prompt_category(body.category) if body.category is not None else None,
            target_capability_tags=(
                frozenset(body.target_capability_tags)
                if body.target_capability_tags is not None
                else None
            ),
        )
    )
    return ResponseEnvelope(data=_to_template_schema(result), meta=_meta())


@router.delete("/prompts/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_prompt_template(
    template_id: UUID,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[DeletePromptTemplateUseCase, Depends(get_delete_prompt_template_use_case)],
) -> None:
    await use_case.execute(
        DeletePromptTemplateRequest(actor_id=principal.user_id, template_id=template_id)
    )


@router.post(
    "/prompts/{template_id}/versions",
    response_model=ResponseEnvelope[PromptVersionResponseSchema],
    status_code=status.HTTP_201_CREATED,
)
async def register_prompt_version(
    template_id: UUID,
    body: RegisterPromptVersionRequestSchema,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[
        RegisterPromptVersionUseCase, Depends(get_register_prompt_version_use_case)
    ],
) -> ResponseEnvelope[PromptVersionResponseSchema]:
    result = await use_case.execute(
        RegisterPromptVersionRequest(
            actor_id=principal.user_id,
            template_id=template_id,
            version_label=body.version_label,
            body=body.body,
            variables=tuple(
                VariableSpec(
                    name=v.name,
                    is_required=v.is_required,
                    default_value=v.default_value,
                    description=v.description,
                )
                for v in body.variables
            ),
        )
    )
    return ResponseEnvelope(data=_to_prompt_version_schema(result), meta=_meta())


@router.get(
    "/prompts/{template_id}/versions",
    response_model=ResponseEnvelope[list[PromptVersionResponseSchema]],
)
async def list_prompt_versions(
    template_id: UUID,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[ListPromptVersionsUseCase, Depends(get_list_prompt_versions_use_case)],
) -> ResponseEnvelope[list[PromptVersionResponseSchema]]:
    results = await use_case.execute(template_id)
    return ResponseEnvelope(
        data=[_to_prompt_version_schema(result) for result in results], meta=_meta()
    )


@router.put(
    "/prompts/{template_id}/versions/{version_id}/promote",
    response_model=ResponseEnvelope[PromptVersionResponseSchema],
)
async def promote_prompt_version(
    template_id: UUID,
    version_id: UUID,
    body: PromoteVersionRequestSchema,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[PromotePromptVersionUseCase, Depends(get_promote_prompt_version_use_case)],
) -> ResponseEnvelope[PromptVersionResponseSchema]:
    result = await use_case.execute(
        PromotePromptVersionRequest(
            actor_id=principal.user_id,
            template_id=template_id,
            version_id=version_id,
            target_status=_parse_rollout_status(body.target_status),
        )
    )
    return ResponseEnvelope(data=_to_prompt_version_schema(result), meta=_meta())


@router.put(
    "/prompts/{template_id}/versions/{version_id}/approve",
    response_model=ResponseEnvelope[PromptVersionResponseSchema],
)
async def approve_prompt_version(
    template_id: UUID,
    version_id: UUID,
    principal: _ApproverPrincipalDep,
    use_case: Annotated[ApprovePromptVersionUseCase, Depends(get_approve_prompt_version_use_case)],
) -> ResponseEnvelope[PromptVersionResponseSchema]:
    result = await use_case.execute(
        ApprovePromptVersionRequest(
            actor_id=principal.user_id, template_id=template_id, version_id=version_id
        )
    )
    return ResponseEnvelope(data=_to_prompt_version_schema(result), meta=_meta())


@router.put(
    "/prompts/{template_id}/versions/{version_id}/reject",
    response_model=ResponseEnvelope[PromptVersionResponseSchema],
)
async def reject_prompt_version(
    template_id: UUID,
    version_id: UUID,
    principal: _ApproverPrincipalDep,
    use_case: Annotated[RejectPromptVersionUseCase, Depends(get_reject_prompt_version_use_case)],
) -> ResponseEnvelope[PromptVersionResponseSchema]:
    result = await use_case.execute(
        RejectPromptVersionRequest(
            actor_id=principal.user_id, template_id=template_id, version_id=version_id
        )
    )
    return ResponseEnvelope(data=_to_prompt_version_schema(result), meta=_meta())


@router.post(
    "/prompts/{template_id}/versions/{version_id}/rollback",
    response_model=ResponseEnvelope[PromptVersionResponseSchema],
)
async def rollback_prompt_version(
    template_id: UUID,
    version_id: UUID,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[
        RollbackPromptVersionUseCase, Depends(get_rollback_prompt_version_use_case)
    ],
) -> ResponseEnvelope[PromptVersionResponseSchema]:
    result = await use_case.execute(
        RollbackPromptVersionRequest(
            actor_id=principal.user_id, template_id=template_id, version_id=version_id
        )
    )
    return ResponseEnvelope(data=_to_prompt_version_schema(result), meta=_meta())


@router.post(
    "/prompts/{template_id}/versions/{version_id}/preview",
    response_model=ResponseEnvelope[PreviewPromptVersionResponseSchema],
)
async def preview_prompt_version(
    template_id: UUID,
    version_id: UUID,
    body: PreviewPromptVersionRequestSchema,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[PreviewPromptVersionUseCase, Depends(get_preview_prompt_version_use_case)],
) -> ResponseEnvelope[PreviewPromptVersionResponseSchema]:
    result = await use_case.execute(
        PreviewPromptVersionRequest(
            template_id=template_id, version_id=version_id, variables=body.variables
        )
    )
    return ResponseEnvelope(
        data=PreviewPromptVersionResponseSchema(
            text=result.text,
            missing_required=result.missing_required,
            warnings=result.warnings,
            estimated_tokens=result.estimated_tokens,
        ),
        meta=_meta(),
    )


@router.get(
    "/prompts/{template_id}/versions/{version_id}/diff",
    response_model=ResponseEnvelope[DiffPromptVersionsResponseSchema],
)
async def diff_prompt_versions(
    template_id: UUID,
    version_id: UUID,
    against: UUID,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[DiffPromptVersionsUseCase, Depends(get_diff_prompt_versions_use_case)],
) -> ResponseEnvelope[DiffPromptVersionsResponseSchema]:
    result = await use_case.execute(
        DiffPromptVersionsRequest(
            template_id=template_id, version_id=version_id, against_version_id=against
        )
    )
    return ResponseEnvelope(
        data=DiffPromptVersionsResponseSchema(
            from_label=result.from_label, to_label=result.to_label, diff=result.diff
        ),
        meta=_meta(),
    )


@router.get(
    "/prompts/{template_id}/history",
    response_model=ResponseEnvelope[list[PromptAuditEntryResponseSchema]],
)
async def get_prompt_history(
    template_id: UUID,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[GetPromptHistoryUseCase, Depends(get_prompt_history_use_case)],
) -> ResponseEnvelope[list[PromptAuditEntryResponseSchema]]:
    results = await use_case.execute(GetPromptHistoryRequest(template_id=template_id))
    return ResponseEnvelope(
        data=[
            PromptAuditEntryResponseSchema(
                id=r.id,
                template_id=r.template_id,
                version_id=r.version_id,
                action=r.action,
                actor_id=r.actor_id,
                previous_status=r.previous_status,
                new_status=r.new_status,
                diff=r.diff,
                created_at=r.created_at,
            )
            for r in results
        ],
        meta=_meta(),
    )
