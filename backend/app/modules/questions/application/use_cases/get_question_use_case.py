"""`GetQuestionUseCase` — poll a question's status. For an upload-sourced
question still `PROCESSING_OCR`, this is also where lazy completion
happens: if the linked OCR job has finished, its extracted text is fed
through the same `QuestionAnsweringService` pipeline `AskDoubtUseCase`
uses, and the question transitions to `ANSWERED`/`FAILED` right here —
the same "poll triggers completion" pattern already implicit in this
codebase's job-status endpoints, just extended one step further since
there's no background-task chain connecting OCR completion to answer
generation yet.
"""

from app.application.use_case import UseCase
from app.domain.enums import ProcessingStatus
from app.modules.answer_generation.infrastructure.unit_of_work import AnswerGenerationUnitOfWork
from app.modules.ocr.application.dtos import GetOCRJobRequest
from app.modules.ocr.application.use_cases.get_use_case import GetOCRJobUseCase
from app.modules.questions.application.dtos import AnsweredQuestionDetail, GetQuestionRequest
from app.modules.questions.application.mapping import to_question_summary
from app.modules.questions.application.services.question_answering_service import (
    QuestionAnsweringService,
)
from app.modules.questions.domain.entities import Question
from app.modules.questions.domain.enums import QuestionStatus
from app.modules.questions.domain.exceptions import QuestionNotFoundError
from app.modules.questions.infrastructure.unit_of_work import QuestionsUnitOfWork


class GetQuestionUseCase(UseCase[GetQuestionRequest, AnsweredQuestionDetail]):
    def __init__(
        self,
        uow: QuestionsUnitOfWork,
        answer_generation_uow: AnswerGenerationUnitOfWork,
        get_ocr_job_use_case: GetOCRJobUseCase,
        answering_service: QuestionAnsweringService,
    ) -> None:
        self._uow = uow
        self._answer_generation_uow = answer_generation_uow
        self._get_ocr_job_use_case = get_ocr_job_use_case
        self._answering_service = answering_service

    async def execute(self, request: GetQuestionRequest) -> AnsweredQuestionDetail:
        async with self._uow:
            question = await self._uow.questions.get_by_id_for_user(
                request.question_id, user_id=request.actor_id
            )
        if question is None:
            raise QuestionNotFoundError(f"Question {request.question_id} not found")

        if (
            question.status is QuestionStatus.PROCESSING_OCR
            and question.source_ocr_job_id is not None
        ):
            await self._try_complete_from_ocr(question)

        if question.status is QuestionStatus.ANSWERED and question.answer_id is not None:
            return await self._detail_from_persisted_answer(question)

        return to_answered_detail_pending(question)

    async def _try_complete_from_ocr(self, question: Question) -> None:
        assert question.source_ocr_job_id is not None
        ocr_job = await self._get_ocr_job_use_case.execute(
            GetOCRJobRequest(
                job_id=question.source_ocr_job_id,
                actor_id=question.user_id,
                tenant_id=question.tenant_id,
                can_view_any=False,
            )
        )
        if ocr_job.job.status == ProcessingStatus.FAILED.value:
            question.mark_failed()
            await self._persist(question)
            return

        if ocr_job.job.status not in (
            ProcessingStatus.COMPLETED.value,
            ProcessingStatus.DEGRADED.value,
        ):
            return  # still processing — nothing to do yet

        if not ocr_job.full_text or not ocr_job.full_text.strip():
            question.mark_failed()
            await self._persist(question)
            return

        answer = await self._answering_service.answer(
            conversation_id=question.conversation_id,
            user_id=question.user_id,
            tenant_id=question.tenant_id,
            question_text=ocr_job.full_text,
        )
        question.mark_answered(question_text=ocr_job.full_text, answer_id=answer.answer_id)
        await self._persist(question)

    async def _persist(self, question: Question) -> None:
        async with self._uow:
            await self._uow.questions.save(question)
            await self._uow.commit()

    async def _detail_from_persisted_answer(self, question: Question) -> AnsweredQuestionDetail:
        assert question.answer_id is not None
        async with self._answer_generation_uow:
            answer = await self._answer_generation_uow.answers.get_by_id(question.answer_id)

        summary = to_question_summary(question)
        if answer is None:
            return to_answered_detail_pending(question)

        return AnsweredQuestionDetail(
            question=summary,
            answer_text=answer.answer_text,
            formatted_markdown=answer.formatted_markdown,
            citations=[
                {
                    "chunk_id": str(c.chunk_id),
                    "excerpt": c.excerpt,
                    "confidence": c.confidence,
                    "chapter": c.chapter,
                    "section": c.section,
                    "page_number": c.page_number,
                    "referenced": c.referenced,
                }
                for c in answer.citations
            ],
            confidence_score=answer.confidence_score,
            grounding_score=answer.grounding_score,
            guardrail_passed=answer.guardrail_passed,
        )


def to_answered_detail_pending(question: Question) -> AnsweredQuestionDetail:
    summary = to_question_summary(question)
    return AnsweredQuestionDetail(
        question=summary,
        answer_text=None,
        formatted_markdown=None,
        citations=[],
        confidence_score=None,
        grounding_score=None,
    )
