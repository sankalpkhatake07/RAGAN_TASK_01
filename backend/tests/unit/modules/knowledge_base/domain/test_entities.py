from uuid import uuid4

import pytest

from app.modules.knowledge_base.domain.entities import Document
from app.modules.knowledge_base.domain.enums import DocumentStatus
from app.modules.knowledge_base.domain.exceptions import IllegalDocumentStateError


def _document(status: DocumentStatus = DocumentStatus.PROCESSING) -> Document:
    return Document(title="Calculus 101", created_by=uuid4(), status=status)


def test_mark_ready_from_processing_succeeds() -> None:
    document = _document()
    job_id = uuid4()
    document.mark_ready(processing_job_id=job_id)
    assert document.status is DocumentStatus.READY
    assert document.processing_job_id == job_id


def test_mark_ready_from_ready_raises() -> None:
    document = _document(status=DocumentStatus.READY)
    with pytest.raises(IllegalDocumentStateError):
        document.mark_ready(processing_job_id=uuid4())


def test_mark_failed_from_ready_raises() -> None:
    document = _document(status=DocumentStatus.READY)
    with pytest.raises(IllegalDocumentStateError):
        document.mark_failed()


def test_mark_superseded_sets_pointer() -> None:
    document = _document()
    new_id = uuid4()
    document.mark_superseded(by_document_id=new_id)
    assert document.status is DocumentStatus.SUPERSEDED
    assert document.superseded_by_document_id == new_id
