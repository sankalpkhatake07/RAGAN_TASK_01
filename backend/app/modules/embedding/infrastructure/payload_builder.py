"""Qdrant payload construction and validation (design explanation §5).

Payload deliberately does **not** carry the chunk's full text — Postgres
(`chunks.content`, owned by `app.modules.chunking`) remains the text
source of truth; the payload stays small and query-relevant, carrying
only lineage/taxonomy fields useful for filtered vector search.
"""

from uuid import UUID

from app.modules.chunking.application.dtos import ChunkSummary
from app.modules.embedding.domain.constants import EMBEDDING_PAYLOAD_VERSION
from app.modules.embedding.domain.exceptions import InvalidEmbeddingPayloadError

_REQUIRED_KEYS = ("chunk_id", "processing_job_id", "content_hash", "payload_version")


def build_payload(
    chunk: ChunkSummary,
    *,
    ocr_job_id: UUID,
    tenant_id: UUID | None,
) -> dict[str, object]:
    metadata = chunk.metadata
    payload: dict[str, object] = {
        "payload_version": EMBEDDING_PAYLOAD_VERSION,
        "chunk_id": str(chunk.id),
        "processing_job_id": str(chunk.processing_job_id),
        "ocr_job_id": str(ocr_job_id),
        "tenant_id": str(tenant_id) if tenant_id else None,
        "content_hash": chunk.content_hash,
        "sequence_number": chunk.sequence_number,
        "document_sequence": chunk.document_sequence,
        "chunk_type": metadata.chunk_type if metadata else None,
        "subject": metadata.subject if metadata else None,
        "chapter": metadata.chapter if metadata else None,
        "section": metadata.section if metadata else None,
        "topic": metadata.topic if metadata else None,
        "page_start": metadata.page_start if metadata else None,
        "page_end": metadata.page_end if metadata else None,
        "grade": metadata.grade if metadata else None,
        "language": metadata.language if metadata else None,
        "version": metadata.version if metadata else None,
        "parent_chunk_id": str(chunk.parent_chunk_id) if chunk.parent_chunk_id else None,
    }
    validate_payload(payload)
    return payload


def validate_payload(payload: dict[str, object]) -> None:
    for key in _REQUIRED_KEYS:
        if key not in payload or payload[key] in (None, ""):
            raise InvalidEmbeddingPayloadError(f"Payload is missing required field {key!r}")
