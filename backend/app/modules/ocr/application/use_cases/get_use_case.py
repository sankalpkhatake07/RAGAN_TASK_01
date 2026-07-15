"""Poll an OCR job's status/result (`API_SPEC.md` §3 `GET /ocr/jobs/{job_id}`)."""

from app.application.use_case import UseCase
from app.modules.ocr.application.dtos import GetOCRJobRequest, OCRJobDetail, RegionSummary
from app.modules.ocr.application.mapping import to_job_summary
from app.modules.ocr.domain.exceptions import OCRJobNotFoundError
from app.modules.ocr.infrastructure.unit_of_work import OCRUnitOfWork


class GetOCRJobUseCase(UseCase[GetOCRJobRequest, OCRJobDetail]):
    def __init__(self, uow: OCRUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: GetOCRJobRequest) -> OCRJobDetail:
        async with self._uow:
            job = await self._uow.jobs.get_by_id_for_tenant(
                request.job_id, tenant_id=request.tenant_id
            )
            if job is None or (job.user_id != request.actor_id and not request.can_view_any):
                raise OCRJobNotFoundError(f"OCR job {request.job_id} not found")

            result = await self._uow.results.get_by_job_id(request.job_id)
            regions: list[RegionSummary] = []
            if result is not None:
                pages = await self._uow.pages.list_for_job(request.job_id)
                page_numbers = {page.id: page.page_number for page in pages}
                for region in await self._uow.regions.list_for_job(request.job_id):
                    regions.append(
                        RegionSummary(
                            id=region.id,
                            page_number=page_numbers.get(region.ocr_page_id, 0),
                            region_type=region.region_type.value,
                            text=region.text,
                            bounding_box=region.bounding_box.as_tuple(),
                            confidence=region.confidence,
                            reading_order=region.reading_order,
                            engine_used=region.engine_used.value,
                        )
                    )

            return OCRJobDetail(
                job=to_job_summary(job),
                full_text=result.full_text if result else None,
                regions=regions,
            )
