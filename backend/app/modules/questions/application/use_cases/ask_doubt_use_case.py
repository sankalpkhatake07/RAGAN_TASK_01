"""`AskDoubtUseCase` — Question Orchestration's core capability, and the
first caller to actually connect Retrieval (Milestone 7), Memory
(Milestone 11), and Answer Generation (Milestone 11) end to end. Each of
those existed as a real, tested, independently-callable capability with
no orchestrating caller until now. Also the first real trigger point
for Notifications (Milestone 12): if the caller supplies a webhook URL,
a `question_answered` notification fires once generation completes.
"""

from app.application.use_case import UseCase
from app.modules.notifications.application.dtos import SendNotificationRequest
from app.modules.notifications.application.use_cases.send_notification_use_case import (
    SendNotificationUseCase,
)
from app.modules.notifications.domain.enums import NotificationChannel, NotificationEventType
from app.modules.questions.application.dtos import AnsweredQuestionDetail, AskDoubtRequest
from app.modules.questions.application.mapping import to_answered_detail, to_question_summary
from app.modules.questions.application.services.question_answering_service import (
    QuestionAnsweringService,
)
from app.modules.questions.domain.entities import Question
from app.modules.questions.domain.enums import QuestionSource
from app.modules.questions.domain.exceptions import EmptyQuestionTextError
from app.modules.questions.infrastructure.unit_of_work import QuestionsUnitOfWork


class AskDoubtUseCase(UseCase[AskDoubtRequest, AnsweredQuestionDetail]):
    def __init__(
        self,
        uow: QuestionsUnitOfWork,
        answering_service: QuestionAnsweringService,
        send_notification_use_case: SendNotificationUseCase,
    ) -> None:
        self._uow = uow
        self._answering_service = answering_service
        self._send_notification_use_case = send_notification_use_case

    async def execute(self, request: AskDoubtRequest) -> AnsweredQuestionDetail:
        if not request.question_text.strip():
            raise EmptyQuestionTextError("question_text must not be empty")

        question = Question(
            user_id=request.actor_id,
            tenant_id=request.tenant_id,
            conversation_id=request.conversation_id,
            source=QuestionSource.TEXT,
        )
        async with self._uow:
            await self._uow.questions.add(question)
            await self._uow.commit()

        answer = await self._answering_service.answer(
            conversation_id=request.conversation_id,
            user_id=request.actor_id,
            tenant_id=request.tenant_id,
            question_text=request.question_text,
        )

        question.mark_answered(question_text=request.question_text, answer_id=answer.answer_id)
        async with self._uow:
            await self._uow.questions.save(question)
            await self._uow.commit()

        if request.notify_webhook_url:
            await self._send_notification_use_case.execute(
                SendNotificationRequest(
                    user_id=request.actor_id,
                    tenant_id=request.tenant_id,
                    channel=NotificationChannel.WEBHOOK,
                    event_type=NotificationEventType.QUESTION_ANSWERED,
                    target=request.notify_webhook_url,
                    payload={
                        "question_id": str(question.id),
                        "answer_text": answer.answer_text,
                    },
                )
            )

        return to_answered_detail(to_question_summary(question), answer)
