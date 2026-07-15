"""Unit tests for `AskDoubtUseCase` against a fake `QuestionAnsweringService`."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.modules.answer_generation.application.dtos import GenerateAnswerResponse
from app.modules.notifications.application.dtos import (
    NotificationLogSummary,
    SendNotificationRequest,
)
from app.modules.notifications.domain.enums import (
    NotificationChannel,
    NotificationEventType,
    NotificationStatus,
)
from app.modules.questions.application.dtos import AskDoubtRequest
from app.modules.questions.application.use_cases.ask_doubt_use_case import AskDoubtUseCase
from app.modules.questions.domain.enums import QuestionStatus
from app.modules.questions.domain.exceptions import EmptyQuestionTextError
from tests.unit.modules.questions.application.fakes import FakeQuestionsUnitOfWork


class FakeAnsweringService:
    def __init__(self, answer_text: str = "A derivative measures rate of change.") -> None:
        self.answer_text = answer_text
        self.calls: list[dict[str, object]] = []

    async def answer(self, *, conversation_id, user_id, tenant_id, question_text):  # type: ignore[no-untyped-def]
        self.calls.append(
            {
                "conversation_id": conversation_id,
                "user_id": user_id,
                "tenant_id": tenant_id,
                "question_text": question_text,
            }
        )
        return GenerateAnswerResponse(
            answer_id=uuid4(),
            question_text=question_text,
            answer_text=self.answer_text,
            formatted_markdown=self.answer_text,
            formatted_json={"answer": self.answer_text},
            citations=[],
            confidence_score=0.9,
            grounding_score=0.8,
            guardrail_flags=[],
            guardrail_passed=True,
            model_version_id=uuid4(),
            prompt_version_id=uuid4(),
        )


class FakeSendNotificationUseCase:
    def __init__(self) -> None:
        self.calls: list[SendNotificationRequest] = []

    async def execute(self, request: SendNotificationRequest) -> NotificationLogSummary:
        self.calls.append(request)
        return NotificationLogSummary(
            id=uuid4(),
            channel=request.channel,
            event_type=request.event_type,
            target=request.target,
            status=NotificationStatus.SENT,
            error_message=None,
            created_at=datetime.now(UTC),
        )


async def test_ask_doubt_persists_and_returns_answered_question() -> None:
    uow = FakeQuestionsUnitOfWork()
    service = FakeAnsweringService()
    notifier = FakeSendNotificationUseCase()
    use_case = AskDoubtUseCase(uow, service, notifier)

    result = await use_case.execute(
        AskDoubtRequest(
            actor_id=uuid4(),
            tenant_id=None,
            conversation_id=uuid4(),
            question_text="What is a derivative?",
        )
    )

    assert result.question.status is QuestionStatus.ANSWERED
    assert result.answer_text == "A derivative measures rate of change."
    persisted = uow.questions.by_id[result.question.id]
    assert persisted.status is QuestionStatus.ANSWERED
    assert len(service.calls) == 1
    assert len(notifier.calls) == 0


async def test_ask_doubt_rejects_empty_question_text() -> None:
    uow = FakeQuestionsUnitOfWork()
    service = FakeAnsweringService()
    notifier = FakeSendNotificationUseCase()
    use_case = AskDoubtUseCase(uow, service, notifier)

    with pytest.raises(EmptyQuestionTextError):
        await use_case.execute(
            AskDoubtRequest(
                actor_id=uuid4(), tenant_id=None, conversation_id=uuid4(), question_text="   "
            )
        )


async def test_ask_doubt_sends_webhook_notification_when_requested() -> None:
    uow = FakeQuestionsUnitOfWork()
    service = FakeAnsweringService()
    notifier = FakeSendNotificationUseCase()
    use_case = AskDoubtUseCase(uow, service, notifier)

    await use_case.execute(
        AskDoubtRequest(
            actor_id=uuid4(),
            tenant_id=None,
            conversation_id=uuid4(),
            question_text="What is a derivative?",
            notify_webhook_url="https://example.com/webhook",
        )
    )

    assert len(notifier.calls) == 1
    assert notifier.calls[0].channel is NotificationChannel.WEBHOOK
    assert notifier.calls[0].event_type is NotificationEventType.QUESTION_ANSWERED
    assert notifier.calls[0].target == "https://example.com/webhook"
