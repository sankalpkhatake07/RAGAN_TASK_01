"""Redis-backed cache for a conversation's assembled context
(`memory:{conversation_id}`) — avoids re-querying and re-assembling
short-term turns + summary on every turn within a conversation's active
window, the same "cache the expensive assembled result, not the raw
rows" pattern `retrieval.RetrievalCache` established.
"""

import json
from uuid import UUID

from redis.asyncio import Redis

from app.modules.memory.application.dtos import ConversationContext


class MemoryContextCache:
    def __init__(self, redis_client: Redis, *, ttl_seconds: int) -> None:
        self._redis = redis_client
        self._ttl_seconds = ttl_seconds

    async def get(self, conversation_id: UUID) -> ConversationContext | None:
        raw = await self._redis.get(f"memory:{conversation_id}")
        if raw is None:
            return None
        data = json.loads(raw)
        return ConversationContext(
            conversation_id=conversation_id,
            recent_turns=data["recent_turns"],
            summary=data["summary"],
            estimated_tokens=data["estimated_tokens"],
        )

    async def set(self, context: ConversationContext) -> None:
        await self._redis.set(
            f"memory:{context.conversation_id}",
            json.dumps(
                {
                    "recent_turns": context.recent_turns,
                    "summary": context.summary,
                    "estimated_tokens": context.estimated_tokens,
                }
            ),
            ex=self._ttl_seconds,
        )

    async def invalidate(self, conversation_id: UUID) -> None:
        await self._redis.delete(f"memory:{conversation_id}")
