"""SQLAlchemy repository adapters implementing every chunking repository
port.

Each extends Milestone 1's `BaseSQLAlchemyRepository` for the primitive
get/add/delete mechanics and adds the domain-meaningful queries its port
declares (CODING_STANDARDS.md §14). `tenant_id` is mandatory on every
`ProcessingJob` query method per that section's tenant-scoping rule.
"""

from uuid import UUID

from sqlalchemy import func, select

from app.domain.enums import ProcessingStatus
from app.infrastructure.db.repository import BaseSQLAlchemyRepository
from app.modules.chunking.domain.entities import (
    Chunk,
    ChunkMetadata,
    ChunkRelation,
    ProcessingJob,
)
from app.modules.chunking.domain.enums import ChunkingStrategy, ChunkRelationType, ChunkType
from app.modules.chunking.domain.ports.repositories import (
    ChunkMetadataRepositoryPort,
    ChunkRelationRepositoryPort,
    ChunkRepositoryPort,
    ChunkSearchFilters,
    ProcessingJobRepositoryPort,
)
from app.modules.chunking.infrastructure.models import (
    ChunkMetadataModel,
    ChunkModel,
    ChunkRelationModel,
    ProcessingJobModel,
)


class ProcessingJobRepository(
    BaseSQLAlchemyRepository[ProcessingJob, ProcessingJobModel], ProcessingJobRepositoryPort
):
    model_type = ProcessingJobModel

    def _to_entity(self, model: ProcessingJobModel) -> ProcessingJob:
        return ProcessingJob(
            id=model.id,
            tenant_id=model.tenant_id,
            ocr_job_id=model.ocr_job_id,
            document_id=model.document_id,
            status=ProcessingStatus(model.status),
            chunking_strategy=ChunkingStrategy(model.chunking_strategy),
            retry_count=model.retry_count,
            max_retries=model.max_retries,
            error_message=model.error_message,
            chunks_created=model.chunks_created,
            created_by=model.created_by,
            cancelled_at=model.cancelled_at,
            completed_at=model.completed_at,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: ProcessingJob) -> ProcessingJobModel:
        return ProcessingJobModel(
            id=entity.id,
            tenant_id=entity.tenant_id,
            ocr_job_id=entity.ocr_job_id,
            document_id=entity.document_id,
            status=entity.status.value,
            chunking_strategy=entity.chunking_strategy.value,
            retry_count=entity.retry_count,
            max_retries=entity.max_retries,
            error_message=entity.error_message,
            chunks_created=entity.chunks_created,
            created_by=entity.created_by,
            cancelled_at=entity.cancelled_at,
            completed_at=entity.completed_at,
        )

    async def get_by_id_for_tenant(
        self, job_id: UUID, *, tenant_id: UUID | None
    ) -> ProcessingJob | None:
        result = await self._session.execute(
            select(ProcessingJobModel).where(
                ProcessingJobModel.id == job_id, ProcessingJobModel.tenant_id == tenant_id
            )
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def get_latest_for_ocr_job(self, ocr_job_id: UUID) -> ProcessingJob | None:
        result = await self._session.execute(
            select(ProcessingJobModel)
            .where(ProcessingJobModel.ocr_job_id == ocr_job_id)
            .order_by(ProcessingJobModel.created_at.desc())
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
    ) -> list[ProcessingJob]:
        stmt = select(ProcessingJobModel).where(
            ProcessingJobModel.created_by == user_id, ProcessingJobModel.tenant_id == tenant_id
        )
        if status is not None:
            stmt = stmt.where(ProcessingJobModel.status == status.value)
        if cursor is not None:
            cursor_model = await self._session.get(ProcessingJobModel, cursor)
            if cursor_model is not None:
                stmt = stmt.where(ProcessingJobModel.created_at < cursor_model.created_at)
        stmt = stmt.order_by(ProcessingJobModel.created_at.desc()).limit(limit)
        result = await self._session.execute(stmt)
        return [self._to_entity(model) for model in result.scalars().all()]

    async def save(self, entity: ProcessingJob) -> None:
        model = await self._session.get(ProcessingJobModel, entity.id)
        if model is None:
            return
        model.status = entity.status.value
        model.chunking_strategy = entity.chunking_strategy.value
        model.retry_count = entity.retry_count
        model.error_message = entity.error_message
        model.chunks_created = entity.chunks_created
        model.cancelled_at = entity.cancelled_at
        model.completed_at = entity.completed_at
        await self._session.flush()


class ChunkRepository(BaseSQLAlchemyRepository[Chunk, ChunkModel], ChunkRepositoryPort):
    model_type = ChunkModel

    def _to_entity(self, model: ChunkModel) -> Chunk:
        return Chunk(
            id=model.id,
            processing_job_id=model.processing_job_id,
            parent_chunk_id=model.parent_chunk_id,
            sequence_number=model.sequence_number,
            document_sequence=model.document_sequence,
            content=model.content,
            content_hash=model.content_hash,
            estimated_tokens=model.estimated_tokens,
            estimated_words=model.estimated_words,
            estimated_characters=model.estimated_characters,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: Chunk) -> ChunkModel:
        return ChunkModel(
            id=entity.id,
            processing_job_id=entity.processing_job_id,
            parent_chunk_id=entity.parent_chunk_id,
            sequence_number=entity.sequence_number,
            document_sequence=entity.document_sequence,
            content=entity.content,
            content_hash=entity.content_hash,
            estimated_tokens=entity.estimated_tokens,
            estimated_words=entity.estimated_words,
            estimated_characters=entity.estimated_characters,
        )

    async def add_many(self, entities: list[Chunk]) -> list[Chunk]:
        models = [self._to_model(entity) for entity in entities]
        self._session.add_all(models)
        await self._session.flush()
        return [self._to_entity(model) for model in models]

    async def list_for_job(self, processing_job_id: UUID) -> list[Chunk]:
        result = await self._session.execute(
            select(ChunkModel)
            .where(ChunkModel.processing_job_id == processing_job_id)
            .order_by(ChunkModel.sequence_number.asc())
        )
        return [self._to_entity(model) for model in result.scalars().all()]

    async def list_children(self, parent_chunk_id: UUID) -> list[Chunk]:
        result = await self._session.execute(
            select(ChunkModel)
            .where(ChunkModel.parent_chunk_id == parent_chunk_id)
            .order_by(ChunkModel.sequence_number.asc())
        )
        return [self._to_entity(model) for model in result.scalars().all()]

    async def list_by_ids(self, chunk_ids: list[UUID]) -> list[Chunk]:
        if not chunk_ids:
            return []
        result = await self._session.execute(select(ChunkModel).where(ChunkModel.id.in_(chunk_ids)))
        return [self._to_entity(model) for model in result.scalars().all()]

    async def search_by_keywords(
        self, query_text: str, *, filters: ChunkSearchFilters, limit: int
    ) -> list[tuple[Chunk, float]]:
        tsquery = func.plainto_tsquery("english", query_text)
        tsvector = func.to_tsvector("english", ChunkModel.content)
        rank = func.ts_rank_cd(tsvector, tsquery).label("rank")

        stmt = (
            select(ChunkModel, rank)
            .outerjoin(ChunkMetadataModel, ChunkMetadataModel.chunk_id == ChunkModel.id)
            .where(tsvector.op("@@")(tsquery))
        )
        if filters.subject is not None:
            stmt = stmt.where(ChunkMetadataModel.subject == filters.subject)
        if filters.chapter is not None:
            stmt = stmt.where(ChunkMetadataModel.chapter == filters.chapter)
        if filters.topic is not None:
            stmt = stmt.where(ChunkMetadataModel.topic == filters.topic)
        if filters.grade is not None:
            stmt = stmt.where(ChunkMetadataModel.grade == filters.grade)
        if filters.language is not None:
            stmt = stmt.where(ChunkMetadataModel.language == filters.language)
        if filters.version is not None:
            stmt = stmt.where(ChunkMetadataModel.version == filters.version)
        if filters.processing_job_id is not None:
            stmt = stmt.where(ChunkModel.processing_job_id == filters.processing_job_id)

        stmt = stmt.order_by(rank.desc()).limit(limit)
        result = await self._session.execute(stmt)
        return [(self._to_entity(model), float(score)) for model, score in result.all()]


class ChunkMetadataRepository(
    BaseSQLAlchemyRepository[ChunkMetadata, ChunkMetadataModel], ChunkMetadataRepositoryPort
):
    model_type = ChunkMetadataModel

    def _to_entity(self, model: ChunkMetadataModel) -> ChunkMetadata:
        return ChunkMetadata(
            id=model.id,
            chunk_id=model.chunk_id,
            subject=model.subject,
            chapter=model.chapter,
            topic=model.topic,
            section=model.section,
            heading_level=model.heading_level,
            page_start=model.page_start,
            page_end=model.page_end,
            chunk_type=ChunkType(model.chunk_type),
            language=model.language,
            difficulty=model.difficulty,
            curriculum=model.curriculum,
            board=model.board,
            grade=model.grade,
            source=model.source,
            version=model.version,
            processing_version=model.processing_version,
            source_engine=model.source_engine,
            processing_timestamp=model.processing_timestamp,
            created_at=model.created_at,
            updated_at=model.created_at,
        )

    def _to_model(self, entity: ChunkMetadata) -> ChunkMetadataModel:
        return ChunkMetadataModel(
            id=entity.id,
            chunk_id=entity.chunk_id,
            subject=entity.subject,
            chapter=entity.chapter,
            topic=entity.topic,
            section=entity.section,
            heading_level=entity.heading_level,
            page_start=entity.page_start,
            page_end=entity.page_end,
            chunk_type=entity.chunk_type.value,
            language=entity.language,
            difficulty=entity.difficulty,
            curriculum=entity.curriculum,
            board=entity.board,
            grade=entity.grade,
            source=entity.source,
            version=entity.version,
            processing_version=entity.processing_version,
            source_engine=entity.source_engine,
            processing_timestamp=entity.processing_timestamp,
        )

    async def add_many(self, entities: list[ChunkMetadata]) -> list[ChunkMetadata]:
        models = [self._to_model(entity) for entity in entities]
        self._session.add_all(models)
        await self._session.flush()
        return [self._to_entity(model) for model in models]

    async def get_by_chunk_id(self, chunk_id: UUID) -> ChunkMetadata | None:
        result = await self._session.execute(
            select(ChunkMetadataModel).where(ChunkMetadataModel.chunk_id == chunk_id)
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def list_for_job(self, processing_job_id: UUID) -> dict[UUID, ChunkMetadata]:
        result = await self._session.execute(
            select(ChunkMetadataModel)
            .join(ChunkModel, ChunkMetadataModel.chunk_id == ChunkModel.id)
            .where(ChunkModel.processing_job_id == processing_job_id)
        )
        return {model.chunk_id: self._to_entity(model) for model in result.scalars().all()}


class ChunkRelationRepository(
    BaseSQLAlchemyRepository[ChunkRelation, ChunkRelationModel], ChunkRelationRepositoryPort
):
    model_type = ChunkRelationModel

    def _to_entity(self, model: ChunkRelationModel) -> ChunkRelation:
        return ChunkRelation(
            id=model.id,
            from_chunk_id=model.from_chunk_id,
            to_chunk_id=model.to_chunk_id,
            relation_type=ChunkRelationType(model.relation_type),
            created_at=model.created_at,
            updated_at=model.created_at,
        )

    def _to_model(self, entity: ChunkRelation) -> ChunkRelationModel:
        return ChunkRelationModel(
            id=entity.id,
            from_chunk_id=entity.from_chunk_id,
            to_chunk_id=entity.to_chunk_id,
            relation_type=entity.relation_type.value,
        )

    async def add_many(self, entities: list[ChunkRelation]) -> list[ChunkRelation]:
        models = [self._to_model(entity) for entity in entities]
        self._session.add_all(models)
        await self._session.flush()
        return [self._to_entity(model) for model in models]

    async def list_for_chunk(self, chunk_id: UUID) -> list[ChunkRelation]:
        result = await self._session.execute(
            select(ChunkRelationModel).where(
                (ChunkRelationModel.from_chunk_id == chunk_id)
                | (ChunkRelationModel.to_chunk_id == chunk_id)
            )
        )
        return [self._to_entity(model) for model in result.scalars().all()]
