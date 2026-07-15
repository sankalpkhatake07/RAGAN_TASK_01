"""Integration test for the Qdrant connection layer against a real Qdrant instance."""

from app.core.config import get_settings
from app.infrastructure.vectorstore.qdrant_client import create_qdrant_client, ping_qdrant


async def test_qdrant_client_connects(_configured_settings: None) -> None:
    settings = get_settings()
    client = create_qdrant_client(settings)

    assert await ping_qdrant(client) is True

    await client.close()
