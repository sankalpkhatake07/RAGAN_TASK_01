"""Read-only Qdrant search — the dense-search leg (design explanation
§2). A thin wrapper over `AsyncQdrantClient`, built from the same
foundation-level singleton every other module's infra classes use
(`Container.qdrant_client`) — not a cross-module reuse of embedding's
`QdrantCollectionManager`, which is that module's own write-path
infrastructure class.
"""

from dataclasses import dataclass
from uuid import UUID

from qdrant_client import AsyncQdrantClient, models

from app.modules.retrieval.domain.value_objects import RetrievalFilters


@dataclass(frozen=True, slots=True)
class QdrantMatch:
    chunk_id: UUID
    score: float
    payload: dict[str, object]


class QdrantSearchClient:
    def __init__(self, client: AsyncQdrantClient) -> None:
        self._client = client

    def build_filter(self, filters: RetrievalFilters) -> models.Filter | None:
        conditions: list[models.FieldCondition] = []
        if filters.subject is not None:
            conditions.append(
                models.FieldCondition(key="subject", match=models.MatchValue(value=filters.subject))
            )
        if filters.chapter is not None:
            conditions.append(
                models.FieldCondition(key="chapter", match=models.MatchValue(value=filters.chapter))
            )
        if filters.topic is not None:
            conditions.append(
                models.FieldCondition(key="topic", match=models.MatchValue(value=filters.topic))
            )
        if filters.grade is not None:
            conditions.append(
                models.FieldCondition(key="grade", match=models.MatchValue(value=filters.grade))
            )
        if filters.language is not None:
            conditions.append(
                models.FieldCondition(
                    key="language", match=models.MatchValue(value=filters.language)
                )
            )
        if filters.processing_job_id is not None:
            conditions.append(
                models.FieldCondition(
                    key="processing_job_id",
                    match=models.MatchValue(value=str(filters.processing_job_id)),
                )
            )
        if filters.version is not None:
            conditions.append(
                models.FieldCondition(key="version", match=models.MatchValue(value=filters.version))
            )
        if filters.tenant_id is not None:
            conditions.append(
                models.FieldCondition(
                    key="tenant_id", match=models.MatchValue(value=str(filters.tenant_id))
                )
            )

        return models.Filter(must=list(conditions)) if conditions else None

    async def search(
        self,
        collection_name: str,
        *,
        vector: list[float],
        limit: int,
        query_filter: models.Filter | None,
    ) -> list[QdrantMatch]:
        if not await self._client.collection_exists(collection_name):
            return []

        result = await self._client.query_points(
            collection_name=collection_name,
            query=vector,
            limit=limit,
            query_filter=query_filter,
            with_payload=True,
        )
        return [
            QdrantMatch(
                chunk_id=UUID(str(point.payload.get("chunk_id"))),
                score=point.score,
                payload=point.payload or {},
            )
            for point in result.points
            if point.payload and point.payload.get("chunk_id")
        ]
