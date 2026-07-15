"""SQLAlchemy repository adapters implementing every OCR repository port.

Each extends Milestone 1's `BaseSQLAlchemyRepository` for the primitive
get/add/delete mechanics and adds the domain-meaningful queries its port
declares (CODING_STANDARDS.md §14). `tenant_id` is mandatory on every
`OCRJob` query method per that section's tenant-scoping rule.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, select

from app.domain.enums import ProcessingStatus
from app.infrastructure.db.repository import BaseSQLAlchemyRepository
from app.modules.ocr.domain.entities import BoundingBox, OCRJob, OCRPage, OCRRegion, OCRResult
from app.modules.ocr.domain.enums import OCREngine, RegionType, SourceFileType
from app.modules.ocr.domain.ports.repositories import (
    OCRAccuracyStats,
    OCRJobRepositoryPort,
    OCRPageRepositoryPort,
    OCRRegionRepositoryPort,
    OCRResultRepositoryPort,
)
from app.modules.ocr.infrastructure.models import (
    OCRJobModel,
    OCRPageModel,
    OCRRegionModel,
    OCRResultModel,
)


class OCRJobRepository(BaseSQLAlchemyRepository[OCRJob, OCRJobModel], OCRJobRepositoryPort):
    model_type = OCRJobModel

    def _to_entity(self, model: OCRJobModel) -> OCRJob:
        return OCRJob(
            id=model.id,
            tenant_id=model.tenant_id,
            user_id=model.user_id,
            question_id=model.question_id,
            status=ProcessingStatus(model.status),
            source_file_type=SourceFileType(model.source_file_type),
            source_storage_key=model.source_storage_key,
            source_mime_type=model.source_mime_type,
            source_file_size_bytes=model.source_file_size_bytes,
            source_sha256_hash=model.source_sha256_hash,
            hint_subject=model.hint_subject,
            overall_confidence=model.overall_confidence,
            language_detected=model.language_detected,
            engine_used=list(model.engine_used),
            warnings=list(model.warnings),
            retry_count=model.retry_count,
            max_retries=model.max_retries,
            error_message=model.error_message,
            pages_total=model.pages_total,
            pages_completed=model.pages_completed,
            cancelled_at=model.cancelled_at,
            completed_at=model.completed_at,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: OCRJob) -> OCRJobModel:
        return OCRJobModel(
            id=entity.id,
            tenant_id=entity.tenant_id,
            user_id=entity.user_id,
            question_id=entity.question_id,
            status=entity.status.value,
            source_file_type=entity.source_file_type.value,
            source_storage_key=entity.source_storage_key,
            source_mime_type=entity.source_mime_type,
            source_file_size_bytes=entity.source_file_size_bytes,
            source_sha256_hash=entity.source_sha256_hash,
            hint_subject=entity.hint_subject,
            overall_confidence=entity.overall_confidence,
            language_detected=entity.language_detected,
            engine_used=list(entity.engine_used),
            warnings=list(entity.warnings),
            retry_count=entity.retry_count,
            max_retries=entity.max_retries,
            error_message=entity.error_message,
            pages_total=entity.pages_total,
            pages_completed=entity.pages_completed,
            cancelled_at=entity.cancelled_at,
            completed_at=entity.completed_at,
        )

    async def get_by_id_for_tenant(
        self, job_id: UUID, *, tenant_id: UUID | None, for_update: bool = False
    ) -> OCRJob | None:
        stmt = select(OCRJobModel).where(
            OCRJobModel.id == job_id, OCRJobModel.tenant_id == tenant_id
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def get_by_id_locked(self, job_id: UUID) -> OCRJob | None:
        model = await self._session.get(OCRJobModel, job_id, with_for_update=True)
        return self._to_entity(model) if model else None

    async def get_by_source_hash(
        self, sha256_hash: str, *, tenant_id: UUID | None
    ) -> OCRJob | None:
        result = await self._session.execute(
            select(OCRJobModel)
            .where(
                OCRJobModel.source_sha256_hash == sha256_hash,
                OCRJobModel.tenant_id == tenant_id,
            )
            .order_by(OCRJobModel.created_at.desc())
        )
        model = result.scalars().first()
        return self._to_entity(model) if model else None

    async def list_for_user(
        self,
        user_id: UUID,
        *,
        tenant_id: UUID | None,
        status: ProcessingStatus | None,
        limit: int,
        cursor: UUID | None,
    ) -> list[OCRJob]:
        stmt = select(OCRJobModel).where(
            OCRJobModel.user_id == user_id, OCRJobModel.tenant_id == tenant_id
        )
        if status is not None:
            stmt = stmt.where(OCRJobModel.status == status.value)
        if cursor is not None:
            cursor_model = await self._session.get(OCRJobModel, cursor)
            if cursor_model is not None:
                stmt = stmt.where(OCRJobModel.created_at < cursor_model.created_at)
        stmt = stmt.order_by(OCRJobModel.created_at.desc()).limit(limit)
        result = await self._session.execute(stmt)
        return [self._to_entity(model) for model in result.scalars().all()]

    async def list_queued(self, *, limit: int) -> list[OCRJob]:
        result = await self._session.execute(
            select(OCRJobModel)
            .where(OCRJobModel.status == ProcessingStatus.QUEUED.value)
            .order_by(OCRJobModel.created_at.asc())
            .limit(limit)
        )
        return [self._to_entity(model) for model in result.scalars().all()]

    async def save(self, entity: OCRJob) -> None:
        model = await self._session.get(OCRJobModel, entity.id)
        if model is None:
            return
        model.status = entity.status.value
        model.overall_confidence = entity.overall_confidence
        model.language_detected = entity.language_detected
        model.engine_used = list(entity.engine_used)
        model.warnings = list(entity.warnings)
        model.retry_count = entity.retry_count
        model.error_message = entity.error_message
        model.pages_total = entity.pages_total
        model.pages_completed = entity.pages_completed
        model.cancelled_at = entity.cancelled_at
        model.completed_at = entity.completed_at
        await self._session.flush()

    async def accuracy_stats_since(self, *, since: datetime) -> OCRAccuracyStats:
        result = await self._session.execute(
            select(OCRJobModel.status, OCRJobModel.overall_confidence).where(
                OCRJobModel.created_at >= since
            )
        )
        rows = result.all()
        total = len(rows)
        completed = sum(1 for status, _ in rows if status == ProcessingStatus.COMPLETED.value)
        degraded = sum(1 for status, _ in rows if status == ProcessingStatus.DEGRADED.value)
        failed = sum(1 for status, _ in rows if status == ProcessingStatus.FAILED.value)
        confidences = [float(c) for _, c in rows if c is not None]
        average_confidence = sum(confidences) / len(confidences) if confidences else None
        return OCRAccuracyStats(
            total_jobs=total,
            completed_count=completed,
            degraded_count=degraded,
            failed_count=failed,
            average_confidence=average_confidence,
        )


class OCRPageRepository(BaseSQLAlchemyRepository[OCRPage, OCRPageModel], OCRPageRepositoryPort):
    model_type = OCRPageModel

    def _to_entity(self, model: OCRPageModel) -> OCRPage:
        return OCRPage(
            id=model.id,
            ocr_job_id=model.ocr_job_id,
            page_number=model.page_number,
            width_px=model.width_px,
            height_px=model.height_px,
            created_at=model.created_at,
            updated_at=model.created_at,
        )

    def _to_model(self, entity: OCRPage) -> OCRPageModel:
        return OCRPageModel(
            id=entity.id,
            ocr_job_id=entity.ocr_job_id,
            page_number=entity.page_number,
            width_px=entity.width_px,
            height_px=entity.height_px,
        )

    async def list_for_job(self, ocr_job_id: UUID) -> list[OCRPage]:
        result = await self._session.execute(
            select(OCRPageModel)
            .where(OCRPageModel.ocr_job_id == ocr_job_id)
            .order_by(OCRPageModel.page_number.asc())
        )
        return [self._to_entity(model) for model in result.scalars().all()]

    async def delete_for_job(self, ocr_job_id: UUID) -> None:
        await self._session.execute(
            delete(OCRPageModel).where(OCRPageModel.ocr_job_id == ocr_job_id)
        )
        await self._session.flush()


class OCRRegionRepository(
    BaseSQLAlchemyRepository[OCRRegion, OCRRegionModel], OCRRegionRepositoryPort
):
    model_type = OCRRegionModel

    def _to_entity(self, model: OCRRegionModel) -> OCRRegion:
        x0, y0, x1, y1 = model.bounding_box
        return OCRRegion(
            id=model.id,
            ocr_page_id=model.ocr_page_id,
            region_type=RegionType(model.region_type),
            text=model.text,
            bounding_box=BoundingBox(x0=x0, y0=y0, x1=x1, y1=y1),
            confidence=model.confidence,
            reading_order=model.reading_order,
            engine_used=OCREngine(model.engine_used),
            created_at=model.created_at,
            updated_at=model.created_at,
        )

    def _to_model(self, entity: OCRRegion) -> OCRRegionModel:
        return OCRRegionModel(
            id=entity.id,
            ocr_page_id=entity.ocr_page_id,
            region_type=entity.region_type.value,
            text=entity.text,
            bounding_box=list(entity.bounding_box.as_tuple()),
            confidence=entity.confidence,
            reading_order=entity.reading_order,
            engine_used=entity.engine_used.value,
        )

    async def list_for_page(self, ocr_page_id: UUID) -> list[OCRRegion]:
        result = await self._session.execute(
            select(OCRRegionModel)
            .where(OCRRegionModel.ocr_page_id == ocr_page_id)
            .order_by(OCRRegionModel.reading_order.asc())
        )
        return [self._to_entity(model) for model in result.scalars().all()]

    async def list_for_job(
        self, ocr_job_id: UUID, *, region_type: RegionType | None = None
    ) -> list[OCRRegion]:
        stmt = (
            select(OCRRegionModel)
            .join(OCRPageModel, OCRRegionModel.ocr_page_id == OCRPageModel.id)
            .where(OCRPageModel.ocr_job_id == ocr_job_id)
        )
        if region_type is not None:
            stmt = stmt.where(OCRRegionModel.region_type == region_type.value)
        stmt = stmt.order_by(OCRPageModel.page_number.asc(), OCRRegionModel.reading_order.asc())
        result = await self._session.execute(stmt)
        return [self._to_entity(model) for model in result.scalars().all()]


class OCRResultRepository(
    BaseSQLAlchemyRepository[OCRResult, OCRResultModel], OCRResultRepositoryPort
):
    model_type = OCRResultModel

    def _to_entity(self, model: OCRResultModel) -> OCRResult:
        return OCRResult(
            id=model.id,
            ocr_job_id=model.ocr_job_id,
            full_text=model.full_text,
            overall_confidence=model.overall_confidence,
            language=model.language,
            page_count=model.page_count,
            region_count=model.region_count,
            warnings=list(model.warnings),
            created_at=model.created_at,
            updated_at=model.created_at,
        )

    def _to_model(self, entity: OCRResult) -> OCRResultModel:
        return OCRResultModel(
            id=entity.id,
            ocr_job_id=entity.ocr_job_id,
            full_text=entity.full_text,
            overall_confidence=entity.overall_confidence,
            language=entity.language,
            page_count=entity.page_count,
            region_count=entity.region_count,
            warnings=list(entity.warnings),
        )

    async def get_by_job_id(self, ocr_job_id: UUID) -> OCRResult | None:
        result = await self._session.execute(
            select(OCRResultModel).where(OCRResultModel.ocr_job_id == ocr_job_id)
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def delete_for_job(self, ocr_job_id: UUID) -> None:
        await self._session.execute(
            delete(OCRResultModel).where(OCRResultModel.ocr_job_id == ocr_job_id)
        )
        await self._session.flush()
