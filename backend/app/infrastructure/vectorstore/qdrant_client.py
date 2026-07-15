"""Qdrant client factory.

No collections are created in Milestone 1 (that's owned by the Knowledge
& RAG module, RAG_DESIGN.md §3) — this module only establishes the shared,
process-wide client connection and a liveness check used by the readiness
probe.
"""

from qdrant_client import AsyncQdrantClient

from app.core.config import Settings


def create_qdrant_client(settings: Settings) -> AsyncQdrantClient:
    """Create the process-wide async Qdrant client from validated settings."""

    return AsyncQdrantClient(url=str(settings.qdrant_url), api_key=settings.qdrant_api_key)


async def ping_qdrant(client: AsyncQdrantClient) -> bool:
    """Return whether Qdrant responds (used by the readiness probe)."""

    await client.get_collections()
    return True
