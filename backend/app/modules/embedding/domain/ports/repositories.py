"""Repository ports for every embedding aggregate.

Each extends the generic `RepositoryPort[EntityT]` (Milestone 1) with
domain-meaningful methods (CODING_STANDARDS.md §14). `tenant_id` is
mandatory on every `EmbeddingJob` query method per that section's
tenant-scoping rule; `EmbeddingVersion` is platform-wide (no tenant
scoping), the same way `AIModel`/`PromptTemplate` are.
"""

from abc import abstractmethod
from uuid import UUID

from app.domain.enums import ProcessingStatus
from app.domain.ports.repository import RepositoryPort
from app.modules.embedding.domain.entities import Embedding, EmbeddingJob, EmbeddingVersion


class EmbeddingVersionRepositoryPort(RepositoryPort[EmbeddingVersion]):
    @abstractmethod
    async def get_active(self) -> EmbeddingVersion | None:
        """Return the single currently-active version, if any."""

    @abstractmethod
    async def list_all(self) -> list[EmbeddingVersion]: ...

    @abstractmethod
    async def save(self, entity: EmbeddingVersion) -> None:
        """Persist mutations to an already-tracked version."""


class EmbeddingJobRepositoryPort(RepositoryPort[EmbeddingJob]):
    @abstractmethod
    async def get_by_id_for_tenant(
        self, job_id: UUID, *, tenant_id: UUID | None
    ) -> EmbeddingJob | None: ...

    @abstractmethod
    async def list_for_user(
        self,
        user_id: UUID,
        *,
        tenant_id: UUID | None,
        status: ProcessingStatus | None,
        limit: int,
        cursor: UUID | None,
    ) -> list[EmbeddingJob]: ...

    @abstractmethod
    async def save(self, entity: EmbeddingJob) -> None:
        """Persist mutations to an already-tracked job."""


class EmbeddingRepositoryPort(RepositoryPort[Embedding]):
    @abstractmethod
    async def add_many(self, entities: list[Embedding]) -> list[Embedding]:
        """Batch-insert embedding metadata rows in one flush."""

    @abstractmethod
    async def get_by_chunk_and_version(
        self, chunk_id: UUID, *, embedding_version_id: UUID
    ) -> Embedding | None:
        """Incremental-indexing check: is this chunk already embedded
        under this version?"""

    @abstractmethod
    async def get_by_content_hash_and_version(
        self, content_hash: str, *, embedding_version_id: UUID
    ) -> Embedding | None:
        """Duplicate-detection check: has any chunk with this exact
        content already been embedded under this version?"""

    @abstractmethod
    async def list_for_job(self, embedding_job_id: UUID) -> list[Embedding]: ...

    @abstractmethod
    async def list_for_processing_job(self, processing_job_id: UUID) -> list[Embedding]:
        """Every embedding produced (across all embedding jobs) for a
        given chunking `ProcessingJob` — used by "Delete Embeddings" to
        find every Qdrant point that needs removing."""

    @abstractmethod
    async def delete_many(self, ids: list[UUID]) -> None: ...
