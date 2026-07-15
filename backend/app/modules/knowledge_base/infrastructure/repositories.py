from uuid import UUID

from sqlalchemy import select

from app.infrastructure.db.repository import BaseSQLAlchemyRepository
from app.modules.knowledge_base.domain.entities import Document
from app.modules.knowledge_base.domain.enums import DocumentStatus
from app.modules.knowledge_base.domain.ports.repositories import DocumentRepositoryPort
from app.modules.knowledge_base.infrastructure.models import DocumentModel


class DocumentRepository(BaseSQLAlchemyRepository[Document, DocumentModel], DocumentRepositoryPort):
    model_type = DocumentModel

    def _to_entity(self, model: DocumentModel) -> Document:
        return Document(
            id=model.id,
            tenant_id=model.tenant_id,
            title=model.title,
            subject=model.subject,
            grade_level=model.grade_level,
            version=model.version,
            status=DocumentStatus(model.status),
            created_by=model.created_by,
            source_ocr_job_id=model.source_ocr_job_id,
            processing_job_id=model.processing_job_id,
            superseded_by_document_id=model.superseded_by_document_id,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def _to_model(self, entity: Document) -> DocumentModel:
        return DocumentModel(
            id=entity.id,
            tenant_id=entity.tenant_id,
            title=entity.title,
            subject=entity.subject,
            grade_level=entity.grade_level,
            version=entity.version,
            status=entity.status.value,
            created_by=entity.created_by,
            source_ocr_job_id=entity.source_ocr_job_id,
            processing_job_id=entity.processing_job_id,
            superseded_by_document_id=entity.superseded_by_document_id,
        )

    async def save(self, entity: Document) -> None:
        model = await self._session.get(DocumentModel, entity.id)
        if model is None:
            return
        model.status = entity.status.value
        model.source_ocr_job_id = entity.source_ocr_job_id
        model.processing_job_id = entity.processing_job_id
        model.superseded_by_document_id = entity.superseded_by_document_id
        await self._session.flush()

    async def list_versions_for_title(
        self, title: str, *, tenant_id: UUID | None
    ) -> list[Document]:
        result = await self._session.execute(
            select(DocumentModel)
            .where(DocumentModel.title == title, DocumentModel.tenant_id == tenant_id)
            .order_by(DocumentModel.version.desc())
        )
        return [self._to_entity(model) for model in result.scalars().all()]

    async def list_all(
        self, *, tenant_id: UUID | None, limit: int = 20, offset: int = 0
    ) -> list[Document]:
        result = await self._session.execute(
            select(DocumentModel)
            .where(DocumentModel.tenant_id == tenant_id)
            .order_by(DocumentModel.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return [self._to_entity(model) for model in result.scalars().all()]
