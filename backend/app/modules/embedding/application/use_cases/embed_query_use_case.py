"""Embeds a single free-text query using the currently-active
`EmbeddingVersion` — published for `app.modules.retrieval` to depend on
for its dense-search leg, the same cross-module reuse pattern chunking
established against OCR.
"""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from app.application.use_case import UseCase
from app.core.config import Settings
from app.modules.embedding.application.services import get_or_create_active_version
from app.modules.embedding.domain.entities import EmbeddingVersion
from app.modules.embedding.domain.ports.provider import EmbeddingProviderPort
from app.modules.embedding.infrastructure.unit_of_work import EmbeddingUnitOfWork

BuildProvider = Callable[[EmbeddingVersion, Settings], EmbeddingProviderPort]


@dataclass(frozen=True, slots=True)
class EmbedQueryRequest:
    query_text: str


@dataclass(frozen=True, slots=True)
class EmbeddedQuery:
    vector: list[float]
    embedding_version_id: UUID
    collection_name: str
    dimension: int


class EmbedQueryUseCase(UseCase[EmbedQueryRequest, EmbeddedQuery]):
    def __init__(
        self, uow: EmbeddingUnitOfWork, build_provider: BuildProvider, settings: Settings
    ) -> None:
        self._uow = uow
        self._build_provider = build_provider
        self._settings = settings

    async def execute(self, request: EmbedQueryRequest) -> EmbeddedQuery:
        async with self._uow:
            version = await get_or_create_active_version(self._uow, self._settings)

        provider = self._build_provider(version, self._settings)
        [vector] = await provider.embed([request.query_text])

        return EmbeddedQuery(
            vector=vector,
            embedding_version_id=version.id,
            collection_name=version.collection_name,
            dimension=version.dimension,
        )
