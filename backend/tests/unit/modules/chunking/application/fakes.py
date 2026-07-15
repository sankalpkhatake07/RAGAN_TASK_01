"""In-memory fakes for chunking application-layer unit tests.

`ChunkingUnitOfWork` (infrastructure) is a concrete class, not a port —
the same documented DIP gap every prior module's fakes note — so these
fakes duck-type its surface rather than formally implementing an
interface. Test files are excluded from `mypy --strict` (`pyproject.toml`).
"""

from datetime import datetime
from types import TracebackType
from typing import Any
from uuid import UUID

from app.domain.audit_log_entry import AuditLogEntry
from app.domain.enums import ProcessingStatus
from app.modules.chunking.domain.entities import Chunk, ChunkMetadata, ChunkRelation, ProcessingJob


class FakeProcessingJobRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, ProcessingJob] = {}

    async def get_by_id(self, entity_id: UUID) -> ProcessingJob | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: ProcessingJob) -> ProcessingJob:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def get_by_id_for_tenant(
        self, job_id: UUID, *, tenant_id: UUID | None
    ) -> ProcessingJob | None:
        job = self.by_id.get(job_id)
        return job if job is not None and job.tenant_id == tenant_id else None

    async def get_latest_for_ocr_job(self, ocr_job_id: UUID) -> ProcessingJob | None:
        matches = [j for j in self.by_id.values() if j.ocr_job_id == ocr_job_id]
        return matches[-1] if matches else None

    async def list_for_user(
        self,
        user_id: UUID,
        *,
        tenant_id: UUID | None,
        status: ProcessingStatus | None,
        limit: int,
        cursor: UUID | None,
    ) -> list[ProcessingJob]:
        jobs = [
            j for j in self.by_id.values() if j.created_by == user_id and j.tenant_id == tenant_id
        ]
        if status is not None:
            jobs = [j for j in jobs if j.status == status]
        return jobs[:limit]

    async def save(self, entity: ProcessingJob) -> None:
        self.by_id[entity.id] = entity


class FakeChunkRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, Chunk] = {}

    async def get_by_id(self, entity_id: UUID) -> Chunk | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: Chunk) -> Chunk:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def add_many(self, entities: list[Chunk]) -> list[Chunk]:
        for entity in entities:
            self.by_id[entity.id] = entity
        return entities

    async def list_for_job(self, processing_job_id: UUID) -> list[Chunk]:
        chunks = [c for c in self.by_id.values() if c.processing_job_id == processing_job_id]
        return sorted(chunks, key=lambda c: c.sequence_number)

    async def list_children(self, parent_chunk_id: UUID) -> list[Chunk]:
        return [c for c in self.by_id.values() if c.parent_chunk_id == parent_chunk_id]

    async def list_by_ids(self, chunk_ids: list[UUID]) -> list[Chunk]:
        return [self.by_id[cid] for cid in chunk_ids if cid in self.by_id]

    async def search_by_keywords(
        self, query_text: str, *, filters: object, limit: int
    ) -> list[tuple[Chunk, float]]:
        tokens = query_text.lower().split()
        matches = [c for c in self.by_id.values() if any(t in c.content.lower() for t in tokens)]
        return [(c, 1.0) for c in matches[:limit]]


class FakeChunkMetadataRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, ChunkMetadata] = {}

    async def get_by_id(self, entity_id: UUID) -> ChunkMetadata | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: ChunkMetadata) -> ChunkMetadata:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def add_many(self, entities: list[ChunkMetadata]) -> list[ChunkMetadata]:
        for entity in entities:
            self.by_id[entity.id] = entity
        return entities

    async def get_by_chunk_id(self, chunk_id: UUID) -> ChunkMetadata | None:
        return next((m for m in self.by_id.values() if m.chunk_id == chunk_id), None)

    async def list_for_job(self, processing_job_id: UUID) -> dict[UUID, ChunkMetadata]:
        return {m.chunk_id: m for m in self.by_id.values()}


class FakeChunkRelationRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, ChunkRelation] = {}

    async def get_by_id(self, entity_id: UUID) -> ChunkRelation | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: ChunkRelation) -> ChunkRelation:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def add_many(self, entities: list[ChunkRelation]) -> list[ChunkRelation]:
        for entity in entities:
            self.by_id[entity.id] = entity
        return entities

    async def list_for_chunk(self, chunk_id: UUID) -> list[ChunkRelation]:
        return [
            r
            for r in self.by_id.values()
            if r.from_chunk_id == chunk_id or r.to_chunk_id == chunk_id
        ]


class FakeAuditLogRepository:
    def __init__(self) -> None:
        self.entries: list[AuditLogEntry] = []

    async def get_by_id(self, entity_id: UUID) -> AuditLogEntry | None:
        return next((e for e in self.entries if e.id == entity_id), None)

    async def add(self, entity: AuditLogEntry) -> AuditLogEntry:
        self.entries.append(entity)
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.entries = [e for e in self.entries if e.id != entity_id]

    async def list_for_actor(self, actor_id: UUID, *, since: datetime | None = None) -> list:
        return [e for e in self.entries if e.actor_id == actor_id]


class FakeChunkingUnitOfWork:
    """Duck-types `ChunkingUnitOfWork`'s surface with in-memory repositories."""

    def __init__(self) -> None:
        self.jobs = FakeProcessingJobRepository()
        self.chunks = FakeChunkRepository()
        self.chunk_metadata = FakeChunkMetadataRepository()
        self.chunk_relations = FakeChunkRelationRepository()
        self.audit_logs = FakeAuditLogRepository()
        self.committed = False

    async def __aenter__(self) -> "FakeChunkingUnitOfWork":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None

    async def commit(self) -> None:
        self.committed = True

    async def rollback(self) -> None:
        pass


class FakeQueuePort:
    def __init__(self) -> None:
        self.enqueued: list[tuple[str, dict[str, Any]]] = []

    async def enqueue(self, task_name: str, payload: dict[str, Any]) -> None:
        self.enqueued.append((task_name, payload))


class _FakeOCRJobSummary:
    def __init__(self, *, status: str) -> None:
        self.status = status


class _FakeOCRJobDetail:
    def __init__(self, *, status: str, regions: list[Any] | None = None) -> None:
        self.job = _FakeOCRJobSummary(status=status)
        self.full_text = None
        self.regions = regions or []


class FakeGetOCRJobUseCase:
    """Stands in for OCR's published `GetOCRJobUseCase` — the chunking
    module reuses that application-layer interface rather than OCR's
    repositories directly, so chunking's own unit tests fake it at that
    same boundary."""

    def __init__(self, *, status: str = "completed", regions: list[Any] | None = None) -> None:
        self._status = status
        self._regions = regions
        self.calls: list[Any] = []

    async def execute(self, request: Any) -> _FakeOCRJobDetail:
        self.calls.append(request)
        return _FakeOCRJobDetail(status=self._status, regions=self._regions)
