"""Global, cross-job keyword search over every chunk (Milestone 7's
sparse-search leg, published for `app.modules.retrieval` to depend on —
the same cross-module reuse pattern this module itself uses against
OCR's `GetOCRJobUseCase`).
"""

from app.application.use_case import UseCase
from app.modules.chunking.application.dtos import ChunkSearchResult, SearchChunksRequest
from app.modules.chunking.application.mapping import to_chunk_summary
from app.modules.chunking.domain.ports.repositories import ChunkSearchFilters
from app.modules.chunking.infrastructure.unit_of_work import ChunkingUnitOfWork


class SearchChunksByKeywordUseCase(UseCase[SearchChunksRequest, list[ChunkSearchResult]]):
    def __init__(self, uow: ChunkingUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: SearchChunksRequest) -> list[ChunkSearchResult]:
        filters = ChunkSearchFilters(
            subject=request.subject,
            chapter=request.chapter,
            topic=request.topic,
            grade=request.grade,
            language=request.language,
            processing_job_id=request.processing_job_id,
            version=request.version,
        )

        async with self._uow:
            matches = await self._uow.chunks.search_by_keywords(
                request.query_text, filters=filters, limit=request.limit
            )
            metadata_by_chunk = {}
            for chunk, _ in matches:
                metadata_by_chunk[chunk.id] = await self._uow.chunk_metadata.get_by_chunk_id(
                    chunk.id
                )

            return [
                ChunkSearchResult(
                    chunk=to_chunk_summary(chunk, metadata_by_chunk.get(chunk.id)),
                    score=score,
                )
                for chunk, score in matches
            ]
