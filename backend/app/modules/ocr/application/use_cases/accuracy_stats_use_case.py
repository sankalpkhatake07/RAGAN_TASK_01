"""Published for `app.modules.analytics` (Milestone 12) — OCR Accuracy."""

from dataclasses import dataclass
from datetime import timedelta

from app.application.use_case import UseCase
from app.modules.ocr.domain.ports.repositories import OCRAccuracyStats
from app.modules.ocr.infrastructure.unit_of_work import OCRUnitOfWork
from app.shared.utils.datetime_utils import utc_now


@dataclass(frozen=True, slots=True)
class GetOCRAccuracyStatsRequest:
    since_hours: int = 24


class GetOCRAccuracyStatsUseCase(UseCase[GetOCRAccuracyStatsRequest, OCRAccuracyStats]):
    def __init__(self, uow: OCRUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: GetOCRAccuracyStatsRequest) -> OCRAccuracyStats:
        since = utc_now() - timedelta(hours=request.since_hours)
        async with self._uow:
            return await self._uow.jobs.accuracy_stats_since(since=since)
