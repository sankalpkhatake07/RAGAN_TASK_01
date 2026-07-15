"""List/history of a user's OCR jobs (`API_SPEC.md` §3 `GET /ocr/jobs`)."""

from app.application.use_case import UseCase
from app.domain.enums import ProcessingStatus
from app.modules.ocr.application.dtos import ListOCRJobsRequest, OCRJobSummary
from app.modules.ocr.application.mapping import to_job_summary
from app.modules.ocr.infrastructure.unit_of_work import OCRUnitOfWork


class ListOCRJobsUseCase(UseCase[ListOCRJobsRequest, list[OCRJobSummary]]):
    def __init__(self, uow: OCRUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: ListOCRJobsRequest) -> list[OCRJobSummary]:
        status = ProcessingStatus(request.status) if request.status else None
        async with self._uow:
            jobs = await self._uow.jobs.list_for_user(
                request.actor_id,
                tenant_id=request.tenant_id,
                status=status,
                limit=request.limit,
                cursor=request.cursor,
            )
            return [to_job_summary(job) for job in jobs]
