"""In-memory fakes for embedding application-layer unit tests.

`EmbeddingUnitOfWork` (infrastructure) is a concrete class, not a port —
the same documented DIP gap every prior module's fakes note — so these
fakes duck-type its surface rather than formally implementing an
interface. Test files are excluded from `mypy --strict` (`pyproject.toml`).
"""

from datetime import datetime
from types import SimpleNamespace, TracebackType
from typing import Any
from uuid import UUID

from app.domain.audit_log_entry import AuditLogEntry
from app.domain.enums import ProcessingStatus
from app.modules.embedding.domain.entities import Embedding, EmbeddingJob, EmbeddingVersion


class FakeEmbeddingVersionRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, EmbeddingVersion] = {}

    async def get_by_id(self, entity_id: UUID) -> EmbeddingVersion | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: EmbeddingVersion) -> EmbeddingVersion:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def get_active(self) -> EmbeddingVersion | None:
        return next((v for v in self.by_id.values() if v.is_active), None)

    async def list_all(self) -> list[EmbeddingVersion]:
        return list(self.by_id.values())

    async def save(self, entity: EmbeddingVersion) -> None:
        self.by_id[entity.id] = entity


class FakeEmbeddingJobRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, EmbeddingJob] = {}

    async def get_by_id(self, entity_id: UUID) -> EmbeddingJob | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: EmbeddingJob) -> EmbeddingJob:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def get_by_id_for_tenant(
        self, job_id: UUID, *, tenant_id: UUID | None
    ) -> EmbeddingJob | None:
        job = self.by_id.get(job_id)
        return job if job is not None and job.tenant_id == tenant_id else None

    async def list_for_user(
        self,
        user_id: UUID,
        *,
        tenant_id: UUID | None,
        status: ProcessingStatus | None,
        limit: int,
        cursor: UUID | None,
    ) -> list[EmbeddingJob]:
        jobs = [
            j for j in self.by_id.values() if j.created_by == user_id and j.tenant_id == tenant_id
        ]
        if status is not None:
            jobs = [j for j in jobs if j.status == status]
        return jobs[:limit]

    async def save(self, entity: EmbeddingJob) -> None:
        self.by_id[entity.id] = entity


class FakeEmbeddingRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, Embedding] = {}

    async def get_by_id(self, entity_id: UUID) -> Embedding | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: Embedding) -> Embedding:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def add_many(self, entities: list[Embedding]) -> list[Embedding]:
        for entity in entities:
            self.by_id[entity.id] = entity
        return entities

    async def get_by_chunk_and_version(
        self, chunk_id: UUID, *, embedding_version_id: UUID
    ) -> Embedding | None:
        return next(
            (
                e
                for e in self.by_id.values()
                if e.chunk_id == chunk_id and e.embedding_version_id == embedding_version_id
            ),
            None,
        )

    async def get_by_content_hash_and_version(
        self, content_hash: str, *, embedding_version_id: UUID
    ) -> Embedding | None:
        return next(
            (
                e
                for e in self.by_id.values()
                if e.content_hash == content_hash and e.embedding_version_id == embedding_version_id
            ),
            None,
        )

    async def list_for_job(self, embedding_job_id: UUID) -> list[Embedding]:
        return [e for e in self.by_id.values() if e.embedding_job_id == embedding_job_id]

    async def list_for_processing_job(self, processing_job_id: UUID) -> list[Embedding]:
        return list(self.by_id.values())

    async def delete_many(self, ids: list[UUID]) -> None:
        for entity_id in ids:
            self.by_id.pop(entity_id, None)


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


class FakeEmbeddingUnitOfWork:
    """Duck-types `EmbeddingUnitOfWork`'s surface with in-memory repositories."""

    def __init__(self) -> None:
        self.versions = FakeEmbeddingVersionRepository()
        self.jobs = FakeEmbeddingJobRepository()
        self.embeddings = FakeEmbeddingRepository()
        self.audit_logs = FakeAuditLogRepository()
        self.committed = False

    async def __aenter__(self) -> "FakeEmbeddingUnitOfWork":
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


class FakeGetProcessingJobUseCase:
    """Stands in for chunking's published `GetProcessingJobUseCase` — the
    embedding module reuses that application-layer interface rather than
    chunking's repositories directly."""

    def __init__(
        self,
        *,
        status: str = "completed",
        chunks: list[Any] | None = None,
        ocr_job_id: UUID | None = None,
    ) -> None:
        self._status = status
        self._chunks = chunks or []
        self._ocr_job_id = ocr_job_id or UUID(int=0)
        self.calls: list[Any] = []

    async def execute(self, request: Any) -> SimpleNamespace:
        self.calls.append(request)
        job = SimpleNamespace(status=self._status, ocr_job_id=self._ocr_job_id)
        return SimpleNamespace(job=job, chunks=self._chunks)


class FakeQdrantCollectionManager:
    def __init__(self) -> None:
        self.ensured_collections: list[tuple[str, int]] = []
        self.upserts: list[tuple[str, list[UUID], list[list[float]], list[dict[str, object]]]] = []
        self.deleted: list[tuple[str, list[UUID]]] = []
        self.vectors_by_point: dict[UUID, list[float]] = {}
        self.stats_by_collection: dict[str, Any] = {}

    async def ensure_collection(self, collection_name: str, *, dimension: int) -> None:
        self.ensured_collections.append((collection_name, dimension))

    async def batch_upsert(
        self,
        collection_name: str,
        *,
        point_ids: list[UUID],
        vectors: list[list[float]],
        payloads: list[dict[str, object]],
    ) -> None:
        self.upserts.append((collection_name, point_ids, vectors, payloads))
        for point_id, vector in zip(point_ids, vectors, strict=True):
            self.vectors_by_point[point_id] = vector

    async def get_vector(self, collection_name: str, point_id: UUID) -> list[float] | None:
        return self.vectors_by_point.get(point_id)

    async def delete_points(self, collection_name: str, *, point_ids: list[UUID]) -> None:
        self.deleted.append((collection_name, point_ids))

    async def get_collection_stats(self, collection_name: str) -> Any:
        return self.stats_by_collection.get(collection_name)


class FakeEmbeddingProvider:
    provider = "fake"

    def __init__(self, *, dimension: int = 4) -> None:
        self.model_id = "fake-model"
        self.dimension = dimension
        self.calls: list[list[str]] = []

    async def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(texts)
        return [[1.0] + [0.0] * (self.dimension - 1) for _ in texts]
