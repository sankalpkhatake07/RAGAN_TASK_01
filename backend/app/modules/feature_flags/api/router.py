"""Feature Flags API routes (`API_SPEC.md` §11: `/admin/flags`).

Every handler: parse request via DTO, call exactly one application use
case, map the result to a response DTO (CODING_STANDARDS.md §13) — no
business logic, no direct repository/adapter access here. Every mutating
route requires `Permission.FEATURE_FLAGS_MANAGE`, reusing the Identity
module's `require_permission`/`AccessTokenClaims` (CODING_STANDARDS.md
§3: a shared, API-layer-only authorization primitive, not a
domain/infrastructure internal).
"""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.schemas.envelope import ResponseEnvelope, ResponseMeta
from app.domain.value_objects import CorrelationId
from app.modules.feature_flags.api.dependencies import (
    get_get_feature_flag_use_case,
    get_list_feature_flags_use_case,
    get_remove_flag_assignment_use_case,
    get_set_flag_assignment_use_case,
    get_upsert_feature_flag_use_case,
)
from app.modules.feature_flags.api.schemas import (
    FeatureFlagResponseSchema,
    FlagAssignmentSchema,
    SetFlagAssignmentRequestSchema,
    UpsertFeatureFlagRequestSchema,
)
from app.modules.feature_flags.application.dtos import (
    FeatureFlagSummary,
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
from app.modules.identity.api.dependencies import require_permission
from app.modules.identity.domain.ports.security import AccessTokenClaims
from app.modules.identity.domain.services.permissions import Permission

router = APIRouter(prefix="/admin/flags", tags=["feature-flags-admin"])

_ManagerPrincipalDep = Annotated[
    AccessTokenClaims, Depends(require_permission(Permission.FEATURE_FLAGS_MANAGE))
]


def _meta() -> ResponseMeta:
    correlation_id = CorrelationId.new()
    return ResponseMeta(correlation_id=str(correlation_id), request_id=str(correlation_id))


def _to_schema(result: FeatureFlagSummary) -> FeatureFlagResponseSchema:
    return FeatureFlagResponseSchema(
        id=result.id,
        key=result.key,
        description=result.description,
        default_enabled=result.default_enabled,
        assignments=[
            FlagAssignmentSchema(targeting_key=a.targeting_key, enabled=a.enabled)
            for a in result.assignments
        ],
        created_at=result.created_at,
        updated_at=result.updated_at,
    )


@router.get("", response_model=ResponseEnvelope[list[FeatureFlagResponseSchema]])
async def list_flags(
    principal: _ManagerPrincipalDep,
    use_case: Annotated[ListFeatureFlagsUseCase, Depends(get_list_feature_flags_use_case)],
) -> ResponseEnvelope[list[FeatureFlagResponseSchema]]:
    results = await use_case.execute(None)
    return ResponseEnvelope(data=[_to_schema(result) for result in results], meta=_meta())


@router.get("/{flag_key}", response_model=ResponseEnvelope[FeatureFlagResponseSchema])
async def get_flag(
    flag_key: str,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[GetFeatureFlagUseCase, Depends(get_get_feature_flag_use_case)],
) -> ResponseEnvelope[FeatureFlagResponseSchema]:
    result = await use_case.execute(flag_key)
    return ResponseEnvelope(data=_to_schema(result), meta=_meta())


@router.put("/{flag_key}", response_model=ResponseEnvelope[FeatureFlagResponseSchema])
async def upsert_flag(
    flag_key: str,
    body: UpsertFeatureFlagRequestSchema,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[UpsertFeatureFlagUseCase, Depends(get_upsert_feature_flag_use_case)],
) -> ResponseEnvelope[FeatureFlagResponseSchema]:
    result = await use_case.execute(
        UpsertFeatureFlagRequest(
            actor_id=principal.user_id,
            key=flag_key,
            description=body.description,
            default_enabled=body.default_enabled,
        )
    )
    return ResponseEnvelope(data=_to_schema(result), meta=_meta())


@router.put(
    "/{flag_key}/assignments/{targeting_key}",
    response_model=ResponseEnvelope[FeatureFlagResponseSchema],
)
async def set_flag_assignment(
    flag_key: str,
    targeting_key: str,
    body: SetFlagAssignmentRequestSchema,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[SetFlagAssignmentUseCase, Depends(get_set_flag_assignment_use_case)],
) -> ResponseEnvelope[FeatureFlagResponseSchema]:
    result = await use_case.execute(
        SetFlagAssignmentRequest(
            actor_id=principal.user_id,
            key=flag_key,
            targeting_key=targeting_key,
            enabled=body.enabled,
        )
    )
    return ResponseEnvelope(data=_to_schema(result), meta=_meta())


@router.delete(
    "/{flag_key}/assignments/{targeting_key}",
    response_model=ResponseEnvelope[FeatureFlagResponseSchema],
)
async def remove_flag_assignment(
    flag_key: str,
    targeting_key: str,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[RemoveFlagAssignmentUseCase, Depends(get_remove_flag_assignment_use_case)],
) -> ResponseEnvelope[FeatureFlagResponseSchema]:
    result = await use_case.execute(
        RemoveFlagAssignmentRequest(
            actor_id=principal.user_id, key=flag_key, targeting_key=targeting_key
        )
    )
    return ResponseEnvelope(data=_to_schema(result), meta=_meta())
