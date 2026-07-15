"""Notifications API — history of a student's own notifications
(`API_SPEC.md` §13, Milestone 12). Sending is triggered internally
(e.g. `AskDoubtUseCase` on answer completion), not by a public "send me
a notification" endpoint — there is no legitimate student- or
admin-facing use case for an arbitrary-send API this milestone.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.schemas.envelope import ResponseEnvelope, ResponseMeta
from app.domain.value_objects import CorrelationId
from app.modules.identity.api.dependencies import CurrentPrincipalDep
from app.modules.notifications.api.dependencies import get_list_notifications_use_case
from app.modules.notifications.api.schemas import NotificationLogResponseSchema
from app.modules.notifications.application.dtos import (
    ListNotificationsRequest,
    NotificationLogSummary,
)
from app.modules.notifications.application.use_cases.list_notifications_use_case import (
    ListNotificationsUseCase,
)

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _meta() -> ResponseMeta:
    correlation_id = CorrelationId.new()
    return ResponseMeta(correlation_id=str(correlation_id), request_id=str(correlation_id))


def _to_schema(summary: NotificationLogSummary) -> NotificationLogResponseSchema:
    return NotificationLogResponseSchema(
        id=summary.id,
        channel=summary.channel.value,
        event_type=summary.event_type.value,
        target=summary.target,
        status=summary.status.value,
        error_message=summary.error_message,
        created_at=summary.created_at,
    )


@router.get("", response_model=ResponseEnvelope[list[NotificationLogResponseSchema]])
async def list_notifications(
    principal: CurrentPrincipalDep,
    use_case: Annotated[ListNotificationsUseCase, Depends(get_list_notifications_use_case)],
    limit: int = Query(default=20, ge=1, le=100),
) -> ResponseEnvelope[list[NotificationLogResponseSchema]]:
    results = await use_case.execute(
        ListNotificationsRequest(user_id=principal.user_id, limit=limit)
    )
    return ResponseEnvelope(data=[_to_schema(r) for r in results], meta=_meta())
