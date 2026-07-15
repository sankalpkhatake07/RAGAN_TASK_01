"""OCR domain entities.

Plain dataclasses extending `app.domain.base_entity.AggregateRoot`
(CODING_STANDARDS.md §11), matching every prior module's convention.
`OCRJob` reuses the foundation `ProcessingStatus` enum
(`app.domain.enums`) rather than redefining job-lifecycle states, per
that enum's own docstring inviting exactly this reuse.
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from app.domain.base_entity import AggregateRoot
from app.domain.enums import ProcessingStatus
from app.modules.ocr.domain.enums import OCREngine, RegionType, SourceFileType
from app.shared.utils.datetime_utils import utc_now


@dataclass(kw_only=True)
class OCRJob(AggregateRoot):
    """A single OCR processing request for one uploaded source file."""

    tenant_id: UUID | None = None
    user_id: UUID
    question_id: UUID | None = None
    status: ProcessingStatus = ProcessingStatus.QUEUED
    source_file_type: SourceFileType
    source_storage_key: str
    source_mime_type: str
    source_file_size_bytes: int
    source_sha256_hash: str
    hint_subject: str | None = None
    overall_confidence: Decimal | None = None
    language_detected: str | None = None
    engine_used: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    retry_count: int = 0
    max_retries: int = 3
    error_message: str | None = None
    pages_total: int | None = None
    pages_completed: int = 0
    cancelled_at: datetime | None = None
    completed_at: datetime | None = None

    @property
    def is_cancelled(self) -> bool:
        return self.cancelled_at is not None

    @property
    def is_terminal(self) -> bool:
        return self.status in (
            ProcessingStatus.COMPLETED,
            ProcessingStatus.DEGRADED,
            ProcessingStatus.FAILED,
        )

    def start_processing(self, *, pages_total: int) -> None:
        if self.status != ProcessingStatus.QUEUED:
            raise ValueError(f"Cannot start processing from status {self.status!r}")
        self.status = ProcessingStatus.PROCESSING
        self.pages_total = pages_total
        self.pages_completed = 0
        self.touch()

    def record_page_completed(self) -> None:
        self.pages_completed += 1
        self.touch()

    def complete(
        self,
        *,
        overall_confidence: Decimal,
        language_detected: str | None,
        engine_used: list[str],
        warnings: list[str],
        degraded: bool,
    ) -> None:
        """Finalize a successfully-processed job.

        `degraded=True` (`OCR_DESIGN.md` §11 — "job marked degraded if all
        engines exhausted" for some region) still yields usable output,
        distinct from `fail()`, which means no usable output at all.
        """

        self.status = ProcessingStatus.DEGRADED if degraded else ProcessingStatus.COMPLETED
        self.overall_confidence = overall_confidence
        self.language_detected = language_detected
        self.engine_used = engine_used
        self.warnings = warnings
        self.completed_at = utc_now()
        self.touch()

    def record_failure(self, error_message: str) -> bool:
        """Record a processing failure. Returns `True` if retries are now
        exhausted (job is terminally `FAILED`), `False` if the job was
        reset to `QUEUED` for another attempt."""

        self.retry_count += 1
        self.error_message = error_message
        self.touch()
        if self.retry_count >= self.max_retries:
            self.status = ProcessingStatus.FAILED
            self.completed_at = utc_now()
            return True
        self.status = ProcessingStatus.QUEUED
        return False

    def cancel(self) -> None:
        if self.status != ProcessingStatus.QUEUED:
            raise ValueError("Only a queued (not yet started) job can be cancelled")
        self.cancelled_at = utc_now()
        self.touch()

    def retry(self) -> None:
        if self.status not in (ProcessingStatus.FAILED, ProcessingStatus.DEGRADED):
            raise ValueError(f"Cannot retry a job in status {self.status!r}")
        self.status = ProcessingStatus.QUEUED
        self.retry_count = 0
        self.error_message = None
        self.pages_completed = 0
        self.touch()


@dataclass(kw_only=True)
class OCRPage(AggregateRoot):
    """One page of an `OCRJob`'s source file (a single image is one page)."""

    ocr_job_id: UUID
    page_number: int
    width_px: int
    height_px: int


@dataclass(frozen=True, slots=True)
class BoundingBox:
    """Normalized `[x0, y0, x1, y1]` image coordinates (`OCR_DESIGN.md` §5)."""

    x0: float
    y0: float
    x1: float
    y1: float

    def as_tuple(self) -> tuple[float, float, float, float]:
        return (self.x0, self.y0, self.x1, self.y1)


@dataclass(kw_only=True)
class OCRRegion(AggregateRoot):
    """A single detected content region within an `OCRPage`."""

    ocr_page_id: UUID
    region_type: RegionType
    text: str | None = None
    """Plain text, LaTeX (for `EQUATION`), or a JSON-encoded structured
    payload (for `TABLE`)."""

    bounding_box: BoundingBox
    confidence: Decimal
    reading_order: int
    engine_used: OCREngine


@dataclass(kw_only=True)
class OCRResult(AggregateRoot):
    """The finalized, aggregated output of a completed `OCRJob` — a 1:1
    child, kept separate from `OCRJob` so "give me the finished text" is a
    single clean row, distinct from the job's own progress bookkeeping."""

    ocr_job_id: UUID
    full_text: str
    overall_confidence: Decimal
    language: str | None
    page_count: int
    region_count: int
    warnings: list[str] = field(default_factory=list)
