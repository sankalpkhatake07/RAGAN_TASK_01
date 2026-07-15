"""SQLAlchemy repository adapters implementing every embedding
repository port (CODING_STANDARDS.md §14).
"""

from uuid import UUID

from sqlalchemy import select

from app.domain.enums import ProcessingStatus
from app.infrastructure.db.repository import BaseSQLAlchemyRepository
from app.modules.embedding.domain.entities import Embedding, EmbeddingJob, EmbeddingVersion
from app.modules.embedding.domain.enums import EmbeddingProvider
from app.modules.embedding.domain.ports.repositories import (
    EmbeddingJobRepositoryPort,
    EmbeddingRepositoryPort,
    EmbeddingVersionRepositoryPort,
)
from app.modules.embedding.infrastructure.models import (
    EmbeddingJobModel,
    EmbeddingModel,
    EmbeddingVersionModel,
)


class EmbeddingVersionRepository(
    BaseSQLAlchemyRepository[EmbeddingVersion, EmbeddingVersionModel],
    EmbeddingVersionRepositoryPort,
):
    model_type = EmbeddingVersionModel

    def _to_entity(self, model: EmbeddingVersionModel) -> EmbeddingVersion:
        return EmbeddingVersion(
            id=model.id,
            provider=EmbeddingProvider(model.provider),
            model_name=model.model_name,
            dimension=model.dimension,
            is_active=model.is_active,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: EmbeddingVersion) -> EmbeddingVersionModel:
        return EmbeddingVersionModel(
            id=entity.id,
            provider=entity.provider.value,
            model_name=entity.model_name,
            dimension=entity.dimension,
            is_active=entity.is_active,
        )

    async def get_active(self) -> EmbeddingVersion | None:
        result = await self._session.execute(
            select(EmbeddingVersionModel).where(EmbeddingVersionModel.is_active.is_(True))
        )
        model = result.scalars().first()
        return self._to_entity(model) if model else None

    async def list_all(self) -> list[EmbeddingVersion]:
        result = await self._session.execute(
            select(EmbeddingVersionModel).order_by(EmbeddingVersionModel.created_at.desc())
        )
        return [self._to_entity(model) for model in result.scalars().all()]

    async def save(self, entity: EmbeddingVersion) -> None:
        model = await self._session.get(EmbeddingVersionModel, entity.id)
        if model is None:
            return
        model.is_active = entity.is_active
        await self._session.flush()


class EmbeddingJobRepository(
    BaseSQLAlchemyRepository[EmbeddingJob, EmbeddingJobModel], EmbeddingJobRepositoryPort
):
    model_type = EmbeddingJobModel

    def _to_entity(self, model: EmbeddingJobModel) -> EmbeddingJob:
        return EmbeddingJob(
            id=model.id,
            tenant_id=model.tenant_id,
            processing_job_id=model.processing_job_id,
            embedding_version_id=model.embedding_version_id,
            status=ProcessingStatus(model.status),
            total_chunks=model.total_chunks,
            embedded_count=model.embedded_count,
            skipped_count=model.skipped_count,
            retry_count=model.retry_count,
            max_retries=model.max_retries,
            error_message=model.error_message,
            created_by=model.created_by,
            cancelled_at=model.cancelled_at,
            completed_at=model.completed_at,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: EmbeddingJob) -> EmbeddingJobModel:
        return EmbeddingJobModel(
            id=entity.id,
            tenant_id=entity.tenant_id,
            processing_job_id=entity.processing_job_id,
            embedding_version_id=entity.embedding_version_id,
            status=entity.status.value,
            total_chunks=entity.total_chunks,
            embedded_count=entity.embedded_count,
            skipped_count=entity.skipped_count,
            retry_count=entity.retry_count,
            max_retries=entity.max_retries,
            error_message=entity.error_message,
            created_by=entity.created_by,
            cancelled_at=entity.cancelled_at,
            completed_at=entity.completed_at,
        )

    async def get_by_id_for_tenant(
        self, job_id: UUID, *, tenant_id: UUID | None
    ) -> EmbeddingJob | None:
        result = await self._session.execute(
            select(EmbeddingJobModel).where(
                EmbeddingJobModel.id == job_id, EmbeddingJobModel.tenant_id == tenant_id
            )
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def list_for_user(
        self,
        user_id: UUID,
        *,
        tenant_id: UUID | None,
        status: ProcessingStatus | None,
        limit: int,
        cursor: UUID | None,
    ) -> list[EmbeddingJob]:
        stmt = select(EmbeddingJobModel).where(
            EmbeddingJobModel.created_by == user_id, EmbeddingJobModel.tenant_id == tenant_id
        )
        if status is not None:
            stmt = stmt.where(EmbeddingJobModel.status == status.value)
        if cursor is not None:
            cursor_model = await self._session.get(EmbeddingJobModel, cursor)
            if cursor_model is not None:
                stmt = stmt.where(EmbeddingJobModel.created_at < cursor_model.created_at)
        stmt = stmt.order_by(EmbeddingJobModel.created_at.desc()).limit(limit)
        result = await self._session.execute(stmt)
        return [self._to_entity(model) for model in result.scalars().all()]

    async def save(self, entity: EmbeddingJob) -> None:
        model = await self._session.get(EmbeddingJobModel, entity.id)
        if model is None:
            return
        model.status = entity.status.value
        model.total_chunks = entity.total_chunks
        model.embedded_count = entity.embedded_count
        model.skipped_count = entity.skipped_count
        model.retry_count = entity.retry_count
        model.error_message = entity.error_message
        model.cancelled_at = entity.cancelled_at
        model.completed_at = entity.completed_at
        await self._session.flush()


class EmbeddingRepository(
    BaseSQLAlchemyRepository[Embedding, EmbeddingModel], EmbeddingRepositoryPort
):
    model_type = EmbeddingModel

    def _to_entity(self, model: EmbeddingModel) -> Embedding:
        return Embedding(
            id=model.id,
            tenant_id=model.tenant_id,
            chunk_id=model.chunk_id,
            embedding_job_id=model.embedding_job_id,
            embedding_version_id=model.embedding_version_id,
            qdrant_point_id=model.qdrant_point_id,
            content_hash=model.content_hash,
            vector_checksum=model.vector_checksum,
            vector_dimension=model.vector_dimension,
            vector_norm=model.vector_norm,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: Embedding) -> EmbeddingModel:
        return EmbeddingModel(
            id=entity.id,
            tenant_id=entity.tenant_id,
            chunk_id=entity.chunk_id,
            embedding_job_id=entity.embedding_job_id,
            embedding_version_id=entity.embedding_version_id,
            qdrant_point_id=entity.qdrant_point_id,
            content_hash=entity.content_hash,
            vector_checksum=entity.vector_checksum,
            vector_dimension=entity.vector_dimension,
            vector_norm=entity.vector_norm,
        )

    async def add_many(self, entities: list[Embedding]) -> list[Embedding]:
        models = [self._to_model(entity) for entity in entities]
        self._session.add_all(models)
        await self._session.flush()
        return [self._to_entity(model) for model in models]

    async def get_by_chunk_and_version(
        self, chunk_id: UUID, *, embedding_version_id: UUID
    ) -> Embedding | None:
        result = await self._session.execute(
            select(EmbeddingModel).where(
                EmbeddingModel.chunk_id == chunk_id,
                EmbeddingModel.embedding_version_id == embedding_version_id,
            )
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def get_by_content_hash_and_version(
        self, content_hash: str, *, embedding_version_id: UUID
    ) -> Embedding | None:
        result = await self._session.execute(
            select(EmbeddingModel)
            .where(
                EmbeddingModel.content_hash == content_hash,
                EmbeddingModel.embedding_version_id == embedding_version_id,
            )
            .order_by(EmbeddingModel.created_at.asc())
        )
        model = result.scalars().first()
        return self._to_entity(model) if model else None

    async def list_for_job(self, embedding_job_id: UUID) -> list[Embedding]:
        result = await self._session.execute(
            select(EmbeddingModel).where(EmbeddingModel.embedding_job_id == embedding_job_id)
        )
        return [self._to_entity(model) for model in result.scalars().all()]

    async def list_for_processing_job(self, processing_job_id: UUID) -> list[Embedding]:
        result = await self._session.execute(
            select(EmbeddingModel)
            .join(EmbeddingJobModel, EmbeddingModel.embedding_job_id == EmbeddingJobModel.id)
            .where(EmbeddingJobModel.processing_job_id == processing_job_id)
        )
        return [self._to_entity(model) for model in result.scalars().all()]

    async def delete_many(self, ids: list[UUID]) -> None:
        if not ids:
            return
        for entity_id in ids:
            model = await self._session.get(EmbeddingModel, entity_id)
            if model is not None:
                await self._session.delete(model)
        await self._session.flush()
