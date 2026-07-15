"""Qdrant collection management (design explanation §5): collection
creation, batch upsert/delete, alias swap, and snapshot support — the one
place this module talks to `AsyncQdrantClient` directly.
"""

from dataclasses import dataclass
from typing import cast
from uuid import UUID

from qdrant_client import AsyncQdrantClient, models

from app.modules.embedding.domain.constants import QDRANT_ACTIVE_ALIAS


@dataclass(frozen=True, slots=True)
class CollectionStats:
    points_count: int | None
    vectors_count: int | None
    status: str | None


class QdrantCollectionManager:
    def __init__(self, client: AsyncQdrantClient) -> None:
        self._client = client

    async def ensure_collection(self, collection_name: str, *, dimension: int) -> None:
        """Idempotent — safe to call even if the collection already
        exists (a real partial-failure mode: a crash between "collection
        created" and "alias swapped" must not corrupt state on retry)."""

        if await self._client.collection_exists(collection_name):
            return
        await self._client.create_collection(
            collection_name=collection_name,
            vectors_config=models.VectorParams(size=dimension, distance=models.Distance.COSINE),
        )

    async def batch_upsert(
        self,
        collection_name: str,
        *,
        point_ids: list[UUID],
        vectors: list[list[float]],
        payloads: list[dict[str, object]],
    ) -> None:
        points = [
            models.PointStruct(id=str(point_id), vector=vector, payload=payload)
            for point_id, vector, payload in zip(point_ids, vectors, payloads, strict=True)
        ]
        await self._client.upsert(collection_name=collection_name, points=points)

    async def get_vector(self, collection_name: str, point_id: UUID) -> list[float] | None:
        """Fetch a previously-upserted point's vector — used by
        duplicate detection to reuse an existing vector for a new
        chunk with identical content, without a second provider call."""

        records = await self._client.retrieve(
            collection_name=collection_name, ids=[str(point_id)], with_vectors=True
        )
        if not records or records[0].vector is None:
            return None
        vector = records[0].vector
        if not isinstance(vector, list) or (vector and not isinstance(vector[0], float)):
            # Named/multi-vector collections aren't used by this module
            # (one plain vector per point) — treat anything else as absent.
            return None
        return cast(list[float], vector)

    async def delete_points(self, collection_name: str, *, point_ids: list[UUID]) -> None:
        if not point_ids:
            return
        await self._client.delete(
            collection_name=collection_name,
            points_selector=models.PointIdsList(points=[str(pid) for pid in point_ids]),
        )

    async def swap_active_alias(self, collection_name: str) -> None:
        """Atomically point `QDRANT_ACTIVE_ALIAS` at `collection_name` —
        deletes the alias from wherever it previously pointed (if
        anywhere) and recreates it, as one multi-operation request so
        retrieval code never observes the alias missing mid-swap."""

        existing = await self._client.get_aliases()
        operations: list[models.AliasOperations] = [
            models.DeleteAliasOperation(
                delete_alias=models.DeleteAlias(alias_name=QDRANT_ACTIVE_ALIAS)
            )
            for alias in existing.aliases
            if alias.alias_name == QDRANT_ACTIVE_ALIAS
        ]
        operations.append(
            models.CreateAliasOperation(
                create_alias=models.CreateAlias(
                    collection_name=collection_name, alias_name=QDRANT_ACTIVE_ALIAS
                )
            )
        )
        await self._client.update_collection_aliases(change_aliases_operations=operations)

    async def get_collection_stats(self, collection_name: str) -> CollectionStats | None:
        if not await self._client.collection_exists(collection_name):
            return None
        info = await self._client.get_collection(collection_name)
        return CollectionStats(
            points_count=info.points_count,
            vectors_count=info.vectors_count,
            status=info.status.value if info.status else None,
        )

    async def create_snapshot(self, collection_name: str) -> str | None:
        snapshot = await self._client.create_snapshot(collection_name=collection_name)
        return snapshot.name if snapshot else None
