"""Unit tests for Qdrant payload construction and validation."""

from uuid import uuid4

import pytest

from app.modules.chunking.application.dtos import ChunkMetadataSummary, ChunkSummary
from app.modules.embedding.domain.constants import EMBEDDING_PAYLOAD_VERSION
from app.modules.embedding.domain.exceptions import InvalidEmbeddingPayloadError
from app.modules.embedding.infrastructure.payload_builder import build_payload, validate_payload
from app.shared.utils.datetime_utils import utc_now


def _chunk(*, with_metadata: bool = True) -> ChunkSummary:
    metadata = (
        ChunkMetadataSummary(
            subject="Math",
            chapter="Chapter 1",
            topic=None,
            section="1.1",
            heading_level=2,
            page_start=1,
            page_end=1,
            chunk_type="paragraph",
            language=None,
            difficulty=None,
            curriculum=None,
            board=None,
            grade=None,
            source="ocr",
            version=1,
            processing_version=1,
            source_engine="tesseract",
            processing_timestamp=utc_now(),
        )
        if with_metadata
        else None
    )
    return ChunkSummary(
        id=uuid4(),
        processing_job_id=uuid4(),
        parent_chunk_id=None,
        sequence_number=0,
        document_sequence=0,
        content="Some chunk content.",
        content_hash="abc123",
        estimated_tokens=5,
        estimated_words=3,
        estimated_characters=20,
        metadata=metadata,
    )


def test_build_payload_includes_required_fields() -> None:
    chunk = _chunk()
    ocr_job_id = uuid4()
    tenant_id = uuid4()

    payload = build_payload(chunk, ocr_job_id=ocr_job_id, tenant_id=tenant_id)

    assert payload["payload_version"] == EMBEDDING_PAYLOAD_VERSION
    assert payload["chunk_id"] == str(chunk.id)
    assert payload["processing_job_id"] == str(chunk.processing_job_id)
    assert payload["ocr_job_id"] == str(ocr_job_id)
    assert payload["tenant_id"] == str(tenant_id)
    assert payload["content_hash"] == "abc123"
    assert payload["chapter"] == "Chapter 1"
    assert payload["chunk_type"] == "paragraph"


def test_build_payload_handles_missing_metadata() -> None:
    chunk = _chunk(with_metadata=False)

    payload = build_payload(chunk, ocr_job_id=uuid4(), tenant_id=None)

    assert payload["chunk_type"] is None
    assert payload["tenant_id"] is None


def test_validate_payload_rejects_missing_required_field() -> None:
    with pytest.raises(InvalidEmbeddingPayloadError, match="chunk_id"):
        validate_payload({"payload_version": 1, "processing_job_id": "x", "content_hash": "y"})
