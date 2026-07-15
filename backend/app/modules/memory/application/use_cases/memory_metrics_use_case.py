"""Published for `app.modules.analytics` (Milestone 12) — Memory Metrics."""

from dataclasses import dataclass
from datetime import timedelta

from app.application.use_case import UseCase
from app.modules.memory.infrastructure.unit_of_work import MemoryUnitOfWork
from app.shared.utils.datetime_utils import utc_now


@dataclass(frozen=True, slots=True)
class GetMemoryMetricsRequest:
    since_hours: int = 24


class GetMemoryMetricsUseCase(UseCase[GetMemoryMetricsRequest, dict[str, int]]):
    def __init__(self, uow: MemoryUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: GetMemoryMetricsRequest) -> dict[str, int]:
        since = utc_now() - timedelta(hours=request.since_hours)
        async with self._uow:
            return await self._uow.memory_items.count_by_type_since(since=since)
