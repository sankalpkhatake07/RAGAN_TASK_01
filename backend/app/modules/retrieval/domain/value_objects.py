"""Retrieval-request value objects — shared between the dense-search
Qdrant filter builder and the sparse-search leg's request to chunking's
`SearchChunksByKeywordUseCase`, so both legs of a hybrid search see the
same candidate universe (design explanation §3).
"""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class RetrievalFilters:
    subject: str | None = None
    chapter: str | None = None
    topic: str | None = None
    grade: str | None = None
    language: str | None = None
    processing_job_id: UUID | None = None
    version: int | None = None
    tenant_id: UUID | None = None
