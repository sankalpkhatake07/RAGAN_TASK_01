"""Unit tests for `EmbedQueryUseCase`."""

from app.core.config import Settings
from app.modules.embedding.application.use_cases.embed_query_use_case import (
    EmbedQueryRequest,
    EmbedQueryUseCase,
)
from app.modules.embedding.domain.entities import EmbeddingVersion
from app.modules.embedding.domain.enums import EmbeddingProvider
from tests.unit.modules.embedding.application.fakes import FakeEmbeddingUnitOfWork


def _settings() -> Settings:
    return Settings(
        database_url="postgresql+asyncpg://u:p@localhost/db",
        redis_url="redis://localhost",
        qdrant_url="http://localhost:6333",
        jwt_private_key="x",
        jwt_public_key="y",
    )


async def test_embed_query_uses_the_active_version() -> None:
    uow = FakeEmbeddingUnitOfWork()
    version = await uow.versions.add(
        EmbeddingVersion(
            provider=EmbeddingProvider.HASHING,
            model_name="hashing-trick-v1",
            dimension=8,
            is_active=True,
        )
    )

    calls: list[tuple[object, object]] = []

    def build_provider(v: object, settings: object) -> object:
        calls.append((v, settings))

        class _Provider:
            async def embed(self, texts: list[str]) -> list[list[float]]:
                return [[1.0] * 8 for _ in texts]

        return _Provider()

    use_case = EmbedQueryUseCase(uow, build_provider, _settings())  # type: ignore[arg-type]
    result = await use_case.execute(EmbedQueryRequest(query_text="what is gravity"))

    assert result.embedding_version_id == version.id
    assert result.dimension == 8
    assert len(result.vector) == 8
    assert len(calls) == 1


async def test_embed_query_bootstraps_a_default_version_when_none_active() -> None:
    uow = FakeEmbeddingUnitOfWork()

    def build_provider(v: EmbeddingVersion, settings: object) -> object:
        class _Provider:
            async def embed(self, texts: list[str]) -> list[list[float]]:
                return [[0.5] * v.dimension for _ in texts]

        return _Provider()

    use_case = EmbedQueryUseCase(uow, build_provider, _settings())  # type: ignore[arg-type]
    result = await use_case.execute(EmbedQueryRequest(query_text="bootstrap me"))

    active = await uow.versions.get_active()
    assert active is not None
    assert result.embedding_version_id == active.id
