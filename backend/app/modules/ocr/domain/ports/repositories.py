"""Repository ports for every OCR aggregate.

Each extends the generic `RepositoryPort[EntityT]` from Milestone 1
(`app.domain.ports.repository`) with domain-meaningful methods
(CODING_STANDARDS.md §14). `tenant_id` is mandatory (not optional) on
every method touching `OCRJob`, per §14's tenant-scoping rule
(SECURITY.md §2a).
"""

from abc import abstractmethod
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.domain.enums import ProcessingStatus
from app.domain.ports.repository import RepositoryPort
from app.modules.ocr.domain.entities import OCRJob, OCRPage, OCRRegion, OCRResult
from app.modules.ocr.domain.enums import RegionType


@dataclass(frozen=True, slots=True)
class OCRAccuracyStats:
    total_jobs: int
    completed_count: int
    degraded_count: int
    failed_count: int
    average_confidence: float | None


class OCRJobRepositoryPort(RepositoryPort[OCRJob]):
    @abstractmethod
    async def get_by_id_for_tenant(
        self, job_id: UUID, *, tenant_id: UUID | None, for_update: bool = False
    ) -> OCRJob | None:
        """`for_update=True` takes a row lock (`SELECT ... FOR UPDATE`) for
        the duration of the caller's transaction — used by any use case
        that reads-then-writes a status transition (e.g. retry) so two
        concurrent requests against the same job serialize instead of
        racing (RELEASE_VALIDATION_REPORT.md Phase 2 blocker remediation)."""

    @abstractmethod
    async def get_by_id_locked(self, job_id: UUID) -> OCRJob | None:
        """Like `get_by_id`, but takes a row lock — used by the worker
        pipeline (`ProcessOCRJobUseCase`) so a job can never be picked up
        and reprocessed by two concurrent worker invocations at once."""

    @abstractmethod
    async def get_by_source_hash(
        self, sha256_hash: str, *, tenant_id: UUID | None
    ) -> OCRJob | None:
        """Return a prior completed job for the identical source file, if
        any (`OCR_DESIGN.md` §10's content-hash result-caching)."""

    @abstractmethod
    async def list_for_user(
        self,
        user_id: UUID,
        *,
        tenant_id: UUID | None,
        status: ProcessingStatus | None,
        limit: int,
        cursor: UUID | None,
    ) -> list[OCRJob]: ...

    @abstractmethod
    async def list_queued(self, *, limit: int) -> list[OCRJob]:
        """Return jobs ready for a worker to pick up — the background
        processor's own work-queue query."""

    @abstractmethod
    async def save(self, entity: OCRJob) -> None:
        """Persist mutations to an already-tracked job."""

    @abstractmethod
    async def accuracy_stats_since(self, *, since: datetime) -> OCRAccuracyStats:
        """Analytics' OCR Accuracy metric — published for
        `app.modules.analytics` (Milestone 12)."""


class OCRPageRepositoryPort(RepositoryPort[OCRPage]):
    @abstractmethod
    async def list_for_job(self, ocr_job_id: UUID) -> list[OCRPage]: ...

    @abstractmethod
    async def delete_for_job(self, ocr_job_id: UUID) -> None:
        """Remove every page (and, via `ON DELETE CASCADE`, every region)
        belonging to `ocr_job_id` — called once, atomically, at the start
        of (re)processing so a retried/re-attempted job starts from a
        clean slate instead of colliding with the previous attempt's rows
        on `uq_ocr_pages_job_id_page_number`."""


class OCRRegionRepositoryPort(RepositoryPort[OCRRegion]):
    @abstractmethod
    async def list_for_page(self, ocr_page_id: UUID) -> list[OCRRegion]: ...

    @abstractmethod
    async def list_for_job(
        self, ocr_job_id: UUID, *, region_type: RegionType | None = None
    ) -> list[OCRRegion]:
        """Return every region across every page of `ocr_job_id`, in
        reading order — the read path `OCRResult` assembly and the
        detailed-result API both use."""


class OCRResultRepositoryPort(RepositoryPort[OCRResult]):
    @abstractmethod
    async def get_by_job_id(self, ocr_job_id: UUID) -> OCRResult | None: ...

    @abstractmethod
    async def delete_for_job(self, ocr_job_id: UUID) -> None:
        """Remove the (at most one, `ocr_job_id` is unique) prior result
        row for `ocr_job_id` — see `OCRPageRepositoryPort.delete_for_job`."""
