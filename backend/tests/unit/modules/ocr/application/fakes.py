"""In-memory fakes for OCR application-layer unit tests.

`OCRUnitOfWork` (infrastructure) is a concrete class, not a port — the
same documented DIP gap every prior module's fakes note — so these fakes
duck-type its surface rather than formally implementing an interface.
Test files are excluded from `mypy --strict` (`pyproject.toml`).
"""

from datetime import datetime
from types import TracebackType
from uuid import UUID

from app.domain.audit_log_entry import AuditLogEntry
from app.domain.enums import ProcessingStatus
from app.domain.ports.object_storage_port import ObjectNotFoundError, StoredObjectRef
from app.domain.ports.virus_scan_port import ScanResult, ScanVerdict
from app.modules.ocr.domain.entities import OCRJob, OCRPage, OCRRegion, OCRResult
from app.modules.ocr.domain.enums import RegionType


class FakeOCRJobRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, OCRJob] = {}

    async def get_by_id(self, entity_id: UUID) -> OCRJob | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: OCRJob) -> OCRJob:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def get_by_id_for_tenant(
        self, job_id: UUID, *, tenant_id: UUID | None, for_update: bool = False
    ) -> OCRJob | None:
        job = self.by_id.get(job_id)
        return job if job is not None and job.tenant_id == tenant_id else None

    async def get_by_id_locked(self, job_id: UUID) -> OCRJob | None:
        return self.by_id.get(job_id)

    async def get_by_source_hash(
        self, sha256_hash: str, *, tenant_id: UUID | None
    ) -> OCRJob | None:
        return next(
            (
                j
                for j in self.by_id.values()
                if j.source_sha256_hash == sha256_hash and j.tenant_id == tenant_id
            ),
            None,
        )

    async def list_for_user(
        self,
        user_id: UUID,
        *,
        tenant_id: UUID | None,
        status: ProcessingStatus | None,
        limit: int,
        cursor: UUID | None,
    ) -> list[OCRJob]:
        jobs = [j for j in self.by_id.values() if j.user_id == user_id and j.tenant_id == tenant_id]
        if status is not None:
            jobs = [j for j in jobs if j.status == status]
        return jobs[:limit]

    async def list_queued(self, *, limit: int) -> list[OCRJob]:
        return [j for j in self.by_id.values() if j.status == ProcessingStatus.QUEUED][:limit]

    async def save(self, entity: OCRJob) -> None:
        self.by_id[entity.id] = entity


class FakeOCRPageRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, OCRPage] = {}

    async def get_by_id(self, entity_id: UUID) -> OCRPage | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: OCRPage) -> OCRPage:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def list_for_job(self, ocr_job_id: UUID) -> list[OCRPage]:
        return [p for p in self.by_id.values() if p.ocr_job_id == ocr_job_id]

    async def delete_for_job(self, ocr_job_id: UUID) -> None:
        self.by_id = {k: v for k, v in self.by_id.items() if v.ocr_job_id != ocr_job_id}


class FakeOCRRegionRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, OCRRegion] = {}

    async def get_by_id(self, entity_id: UUID) -> OCRRegion | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: OCRRegion) -> OCRRegion:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def list_for_page(self, ocr_page_id: UUID) -> list[OCRRegion]:
        return [r for r in self.by_id.values() if r.ocr_page_id == ocr_page_id]

    async def list_for_job(
        self, ocr_job_id: UUID, *, region_type: RegionType | None = None
    ) -> list[OCRRegion]:
        return list(self.by_id.values())


class FakeOCRResultRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, OCRResult] = {}

    async def get_by_id(self, entity_id: UUID) -> OCRResult | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: OCRResult) -> OCRResult:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def get_by_job_id(self, ocr_job_id: UUID) -> OCRResult | None:
        return next((r for r in self.by_id.values() if r.ocr_job_id == ocr_job_id), None)

    async def delete_for_job(self, ocr_job_id: UUID) -> None:
        self.by_id = {k: v for k, v in self.by_id.items() if v.ocr_job_id != ocr_job_id}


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


class FakeOCRUnitOfWork:
    """Duck-types `OCRUnitOfWork`'s surface with in-memory repositories."""

    def __init__(self) -> None:
        self.jobs = FakeOCRJobRepository()
        self.pages = FakeOCRPageRepository()
        self.regions = FakeOCRRegionRepository()
        self.results = FakeOCRResultRepository()
        self.audit_logs = FakeAuditLogRepository()
        self.committed = False

    async def __aenter__(self) -> "FakeOCRUnitOfWork":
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


class FakeObjectStoragePort:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    async def upload(self, key: str, content: bytes, *, content_type: str) -> StoredObjectRef:
        self.objects[key] = content
        return StoredObjectRef(key=key, size_bytes=len(content))

    async def download(self, key: str) -> bytes:
        if key not in self.objects:
            raise ObjectNotFoundError(key)
        return self.objects[key]

    async def generate_signed_url(self, key: str, *, expires_in_seconds: int) -> str:
        return f"https://example.test/{key}"

    async def delete(self, key: str) -> None:
        self.objects.pop(key, None)

    async def exists(self, key: str) -> bool:
        return key in self.objects


class FakeVirusScanPort:
    def __init__(self, *, verdict: ScanVerdict = ScanVerdict.CLEAN) -> None:
        self._verdict = verdict

    async def scan(self, content: bytes) -> ScanResult:
        return ScanResult(verdict=self._verdict)


class FakeOCRProcessingQueuePort:
    def __init__(self) -> None:
        self.enqueued: list[UUID] = []

    async def enqueue(self, ocr_job_id: UUID) -> None:
        self.enqueued.append(ocr_job_id)
