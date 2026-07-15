"""Shared application-layer helper used by more than one use case."""

from app.core.config import Settings
from app.modules.embedding.domain.entities import EmbeddingVersion
from app.modules.embedding.domain.enums import EmbeddingProvider
from app.modules.embedding.infrastructure.unit_of_work import EmbeddingUnitOfWork


async def get_or_create_active_version(
    uow: EmbeddingUnitOfWork, settings: Settings
) -> EmbeddingVersion:
    """Return the currently-active `EmbeddingVersion`, bootstrapping one
    from `Settings.embedding_default_*` the first time this is ever
    called against a fresh deployment (no "Register Embedding Version"
    admin flow exists yet — the default version registers itself lazily,
    the same way `LocalFileSystemStorageAdapter`'s root directory is
    created on first use rather than requiring a separate provisioning
    step)."""

    active = await uow.versions.get_active()
    if active is not None:
        return active

    return await uow.versions.add(
        EmbeddingVersion(
            provider=EmbeddingProvider(settings.embedding_default_provider),
            model_name=settings.embedding_default_model_id,
            dimension=settings.embedding_default_dimension,
            is_active=True,
        )
    )
