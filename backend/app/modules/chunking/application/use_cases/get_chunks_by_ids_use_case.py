"""Hydrates full chunk content for a set of chunk IDs — published for
`app.modules.retrieval`'s context assembly (design explanation §5), since
Qdrant payloads never carry full chunk text.
"""

from dataclasses import dataclass
from uuid import UUID

from app.application.use_case import UseCase
from app.modules.chunking.application.dtos import ChunkSummary
from app.modules.chunking.application.mapping import to_chunk_summary
from app.modules.chunking.infrastructure.unit_of_work import ChunkingUnitOfWork


@dataclass(frozen=True, slots=True)
class GetChunksByIdsRequest:
    chunk_ids: list[UUID]


class GetChunksByIdsUseCase(UseCase[GetChunksByIdsRequest, list[ChunkSummary]]):
    def __init__(self, uow: ChunkingUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: GetChunksByIdsRequest) -> list[ChunkSummary]:
        async with self._uow:
            chunks = await self._uow.chunks.list_by_ids(request.chunk_ids)
            summaries = []
            for chunk in chunks:
                metadata = await self._uow.chunk_metadata.get_by_chunk_id(chunk.id)
                summaries.append(to_chunk_summary(chunk, metadata))
            return summaries
