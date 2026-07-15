"""Dead Letter Queue admin API (`API_SPEC.md` §11, referenced since
Milestone 1, delivered in Milestone 13) — `GET /admin/dlq` lists entries
a Celery task wrote after exhausting its bounded `RetryEngine` retries;
`POST /admin/dlq/{id}/replay` re-enqueues the original task through the
same `QueuePort` every other module already depends on. Gated by the
existing `Permission.AI_PLATFORM_MANAGE` grant — the same operator-only
surface the Analytics Dashboard (Milestone 12, Phase 4) already uses,
rather than minting a near-duplicate permission for one small admin
surface.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.schemas.envelope import ResponseEnvelope, ResponseMeta
from app.domain.value_objects import CorrelationId
from app.modules.background_jobs.api.dependencies import (
    get_list_dead_letters_use_case,
    get_replay_dead_letter_use_case,
)
from app.modules.background_jobs.api.schemas import DeadLetterEntryResponseSchema
from app.modules.background_jobs.application.dtos import (
    DeadLetterEntrySummary,
    ListDeadLettersRequest,
    ReplayDeadLetterRequest,
)
from app.modules.background_jobs.application.use_cases.dead_letter_use_cases import (
    ListDeadLettersUseCase,
    ReplayDeadLetterUseCase,
)
from app.modules.identity.api.dependencies import require_permission
from app.modules.identity.domain.ports.security import AccessTokenClaims
from app.modules.identity.domain.services.permissions import Permission

router = APIRouter(prefix="/admin/dlq", tags=["background-jobs-admin"])

_ManagerPrincipalDep = Annotated[
    AccessTokenClaims, Depends(require_permission(Permission.AI_PLATFORM_MANAGE))
]


def _meta() -> ResponseMeta:
    correlation_id = CorrelationId.new()
    return ResponseMeta(correlation_id=str(correlation_id), request_id=str(correlation_id))


def _to_schema(summary: DeadLetterEntrySummary) -> DeadLetterEntryResponseSchema:
    return DeadLetterEntryResponseSchema(
        id=summary.id,
        task_name=summary.task_name,
        payload=summary.payload,
        error_message=summary.error_message,
        retry_count=summary.retry_count,
        status=summary.status,
        replayed_at=summary.replayed_at,
        created_at=summary.created_at,
    )


@router.get("", response_model=ResponseEnvelope[list[DeadLetterEntryResponseSchema]])
async def list_dead_letters(
    principal: _ManagerPrincipalDep,
    use_case: Annotated[ListDeadLettersUseCase, Depends(get_list_dead_letters_use_case)],
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> ResponseEnvelope[list[DeadLetterEntryResponseSchema]]:
    results = await use_case.execute(ListDeadLettersRequest(limit=limit, offset=offset))
    return ResponseEnvelope(data=[_to_schema(r) for r in results], meta=_meta())


@router.post("/{entry_id}/replay", response_model=ResponseEnvelope[DeadLetterEntryResponseSchema])
async def replay_dead_letter(
    entry_id: UUID,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[ReplayDeadLetterUseCase, Depends(get_replay_dead_letter_use_case)],
) -> ResponseEnvelope[DeadLetterEntryResponseSchema]:
    result = await use_case.execute(
        ReplayDeadLetterRequest(entry_id=entry_id, actor_id=principal.user_id)
    )
    return ResponseEnvelope(data=_to_schema(result), meta=_meta())
