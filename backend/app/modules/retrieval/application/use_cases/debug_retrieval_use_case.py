"""Debug Retrieval (design explanation — REST APIs): full transparency
into a previously-executed search's pipeline internals."""

from app.application.use_case import UseCase
from app.modules.retrieval.application.dtos import DebugRetrievalRequest, DebugRetrievalResponse
from app.modules.retrieval.domain.exceptions import SearchQueryNotFoundError
from app.modules.retrieval.infrastructure.unit_of_work import RetrievalUnitOfWork


class DebugRetrievalUseCase(UseCase[DebugRetrievalRequest, DebugRetrievalResponse]):
    def __init__(self, uow: RetrievalUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: DebugRetrievalRequest) -> DebugRetrievalResponse:
        async with self._uow:
            search_query = await self._uow.search_queries.get_by_id_for_tenant(
                request.search_query_id, tenant_id=request.tenant_id
            )
            if search_query is None or (
                search_query.actor_id != request.actor_id and not request.can_view_any
            ):
                raise SearchQueryNotFoundError(f"Search query {request.search_query_id} not found")

            log = await self._uow.retrieval_logs.get_by_search_query_id(request.search_query_id)
            if log is None:
                raise SearchQueryNotFoundError(f"Search query {request.search_query_id} not found")

            return DebugRetrievalResponse(
                search_query_id=search_query.id,
                query_text=search_query.query_text,
                filters=search_query.filters,
                top_k=search_query.top_k,
                embedding_version_id=log.embedding_version_id,
                dense_result_count=log.dense_result_count,
                sparse_result_count=log.sparse_result_count,
                fused_result_count=log.fused_result_count,
                final_result_count=log.final_result_count,
                confidence_score=log.confidence_score,
                cache_hit=log.cache_hit,
                latency_ms=log.latency_ms,
                result_chunk_ids=log.result_chunk_ids,
            )
