"""Repository ports for every chunking aggregate.

Each extends the generic `RepositoryPort[EntityT]` from Milestone 1
(`app.domain.ports.repository`) with domain-meaningful methods
(CODING_STANDARDS.md §14). `tenant_id` is mandatory on every
`ProcessingJob` query method per that section's tenant-scoping rule.
"""

from abc import abstractmethod
from dataclasses import dataclass
from uuid import UUID

from app.domain.enums import ProcessingStatus
from app.domain.ports.repository import RepositoryPort
from app.modules.chunking.domain.entities import (
    Chunk,
    ChunkMetadata,
    ChunkRelation,
    ProcessingJob,
)


@dataclass(frozen=True, slots=True)
class ChunkSearchFilters:
    """Metadata filters for `ChunkRepositoryPort.search_by_keywords` — a
    port-level query parameter object (domain layer, not an application
    DTO) so the port's signature never depends on an outer layer.
    Mirrors the same filter set `app.modules.retrieval`'s dense-search
    Qdrant filter is built from, so both legs of a hybrid search see the
    same candidate universe.
    """

    subject: str | None = None
    chapter: str | None = None
    topic: str | None = None
    grade: str | None = None
    language: str | None = None
    processing_job_id: UUID | None = None
    version: int | None = None


class ProcessingJobRepositoryPort(RepositoryPort[ProcessingJob]):
    @abstractmethod
    async def get_by_id_for_tenant(
        self, job_id: UUID, *, tenant_id: UUID | None
    ) -> ProcessingJob | None: ...

    @abstractmethod
    async def get_latest_for_ocr_job(self, ocr_job_id: UUID) -> ProcessingJob | None:
        """Return the most recent processing job for `ocr_job_id`, if any
        — used to detect an already-in-flight/completed chunking run
        before starting a new one."""

    @abstractmethod
    async def list_for_user(
        self,
        user_id: UUID,
        *,
        tenant_id: UUID | None,
        status: ProcessingStatus | None,
        limit: int,
        cursor: UUID | None,
    ) -> list[ProcessingJob]: ...

    @abstractmethod
    async def save(self, entity: ProcessingJob) -> None:
        """Persist mutations to an already-tracked job."""


class ChunkRepositoryPort(RepositoryPort[Chunk]):
    @abstractmethod
    async def add_many(self, entities: list[Chunk]) -> list[Chunk]:
        """Batch-insert chunks in one flush — the performance-relevant
        path for a processing job producing dozens/hundreds of rows."""

    @abstractmethod
    async def list_for_job(self, processing_job_id: UUID) -> list[Chunk]:
        """Return every chunk for a job, ordered by `sequence_number`."""

    @abstractmethod
    async def list_children(self, parent_chunk_id: UUID) -> list[Chunk]: ...

    @abstractmethod
    async def list_by_ids(self, chunk_ids: list[UUID]) -> list[Chunk]:
        """Hydrate full chunk content for a set of IDs — used by
        Milestone 7's context assembly to fetch text for dense-search
        results, since Qdrant payloads deliberately never carry full
        chunk text (design explanation §5)."""

    @abstractmethod
    async def search_by_keywords(
        self, query_text: str, *, filters: ChunkSearchFilters, limit: int
    ) -> list[tuple[Chunk, float]]:
        """Real PostgreSQL full-text search (`ts_rank_cd`/
        `plainto_tsquery`) over `content`, joined against
        `chunk_metadata` for the given filters. Returns `(chunk, rank)`
        pairs ordered by descending rank — the sparse-search leg of
        Milestone 7's hybrid retrieval engine."""


class ChunkMetadataRepositoryPort(RepositoryPort[ChunkMetadata]):
    @abstractmethod
    async def add_many(self, entities: list[ChunkMetadata]) -> list[ChunkMetadata]: ...

    @abstractmethod
    async def get_by_chunk_id(self, chunk_id: UUID) -> ChunkMetadata | None: ...

    @abstractmethod
    async def list_for_job(self, processing_job_id: UUID) -> dict[UUID, ChunkMetadata]:
        """Return `{chunk_id: metadata}` for every chunk in a job — a
        single query, avoiding N+1 lookups when assembling job detail."""


class ChunkRelationRepositoryPort(RepositoryPort[ChunkRelation]):
    @abstractmethod
    async def add_many(self, entities: list[ChunkRelation]) -> list[ChunkRelation]: ...

    @abstractmethod
    async def list_for_chunk(self, chunk_id: UUID) -> list[ChunkRelation]: ...
