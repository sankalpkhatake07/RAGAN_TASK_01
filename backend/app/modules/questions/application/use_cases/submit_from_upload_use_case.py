"""`SubmitQuestionFromUploadUseCase` — Upload Image / Upload PDF. Creates
a `Question` first (to get a real ID), then submits it as an OCR job
via the already-existing `SubmitOCRJobUseCase`, linking the two through
`SubmitOCRJobRequest.question_id` — a field that has existed since
Milestone 4 specifically anticipating this integration.
"""

from app.application.use_case import UseCase
from app.modules.ocr.application.dtos import SubmitOCRJobRequest
from app.modules.ocr.application.use_cases.submit_use_case import SubmitOCRJobUseCase
from app.modules.questions.application.dtos import QuestionSummary, SubmitQuestionFromUploadRequest
from app.modules.questions.application.mapping import to_question_summary
from app.modules.questions.domain.entities import Question
from app.modules.questions.domain.enums import QuestionStatus
from app.modules.questions.infrastructure.unit_of_work import QuestionsUnitOfWork


class SubmitQuestionFromUploadUseCase(UseCase[SubmitQuestionFromUploadRequest, QuestionSummary]):
    def __init__(
        self, uow: QuestionsUnitOfWork, submit_ocr_job_use_case: SubmitOCRJobUseCase
    ) -> None:
        self._uow = uow
        self._submit_ocr_job_use_case = submit_ocr_job_use_case

    async def execute(self, request: SubmitQuestionFromUploadRequest) -> QuestionSummary:
        question = Question(
            user_id=request.actor_id,
            tenant_id=request.tenant_id,
            conversation_id=request.conversation_id,
            source=request.source,
            status=QuestionStatus.PROCESSING_OCR,
        )
        async with self._uow:
            await self._uow.questions.add(question)
            await self._uow.commit()

        ocr_job = await self._submit_ocr_job_use_case.execute(
            SubmitOCRJobRequest(
                actor_id=request.actor_id,
                tenant_id=request.tenant_id,
                file_content=request.file_content,
                file_name=request.file_name,
                declared_content_type=request.declared_content_type,
                question_id=question.id,
            )
        )
        question.source_ocr_job_id = ocr_job.id
        async with self._uow:
            await self._uow.questions.save(question)
            await self._uow.commit()

        return to_question_summary(question)
