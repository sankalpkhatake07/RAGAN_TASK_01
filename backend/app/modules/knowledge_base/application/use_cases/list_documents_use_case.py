from app.application.use_case import UseCase
from app.modules.knowledge_base.application.dtos import DocumentSummary, ListDocumentsRequest
from app.modules.knowledge_base.application.mapping import to_document_summary
from app.modules.knowledge_base.infrastructure.unit_of_work import KnowledgeBaseUnitOfWork


class ListDocumentsUseCase(UseCase[ListDocumentsRequest, list[DocumentSummary]]):
    def __init__(self, uow: KnowledgeBaseUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: ListDocumentsRequest) -> list[DocumentSummary]:
        async with self._uow:
            documents = await self._uow.documents.list_all(
                tenant_id=request.tenant_id, limit=request.limit, offset=request.offset
            )
            return [to_document_summary(d) for d in documents]
