from typing import Annotated

from fastapi import Depends

from app.api.dependencies import get_container
from app.core.container import Container
from app.modules.chunking.api.dependencies import get_get_use_case as get_chunking_get_use_case
from app.modules.chunking.api.dependencies import (
    get_submit_use_case as get_chunking_submit_use_case,
)
from app.modules.chunking.application.use_cases.get_use_case import GetProcessingJobUseCase
from app.modules.chunking.application.use_cases.submit_use_case import SubmitProcessingJobUseCase
from app.modules.knowledge_base.application.use_cases.get_document_use_case import (
    GetDocumentUseCase,
)
from app.modules.knowledge_base.application.use_cases.list_documents_use_case import (
    ListDocumentsUseCase,
)
from app.modules.knowledge_base.application.use_cases.upload_document_use_case import (
    UploadDocumentUseCase,
)
from app.modules.knowledge_base.infrastructure.unit_of_work import KnowledgeBaseUnitOfWork
from app.modules.ocr.api.dependencies import get_get_use_case as get_ocr_get_use_case
from app.modules.ocr.api.dependencies import get_submit_use_case as get_ocr_submit_use_case
from app.modules.ocr.application.use_cases.get_use_case import GetOCRJobUseCase
from app.modules.ocr.application.use_cases.submit_use_case import SubmitOCRJobUseCase

ContainerDep = Annotated[Container, Depends(get_container)]


def get_knowledge_base_uow(container: ContainerDep) -> KnowledgeBaseUnitOfWork:
    return KnowledgeBaseUnitOfWork(container.db_session_factory)


KnowledgeBaseUowDep = Annotated[KnowledgeBaseUnitOfWork, Depends(get_knowledge_base_uow)]


def get_upload_document_use_case(
    uow: KnowledgeBaseUowDep,
    submit_ocr_job_use_case: Annotated[SubmitOCRJobUseCase, Depends(get_ocr_submit_use_case)],
) -> UploadDocumentUseCase:
    return UploadDocumentUseCase(uow, submit_ocr_job_use_case)


def get_get_document_use_case(
    uow: KnowledgeBaseUowDep,
    get_ocr_job_use_case: Annotated[GetOCRJobUseCase, Depends(get_ocr_get_use_case)],
    submit_processing_job_use_case: Annotated[
        SubmitProcessingJobUseCase, Depends(get_chunking_submit_use_case)
    ],
    get_processing_job_use_case: Annotated[
        GetProcessingJobUseCase, Depends(get_chunking_get_use_case)
    ],
) -> GetDocumentUseCase:
    return GetDocumentUseCase(
        uow, get_ocr_job_use_case, submit_processing_job_use_case, get_processing_job_use_case
    )


def get_list_documents_use_case(uow: KnowledgeBaseUowDep) -> ListDocumentsUseCase:
    return ListDocumentsUseCase(uow)
