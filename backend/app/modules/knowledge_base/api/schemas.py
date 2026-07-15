from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DocumentResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    title: str
    subject: str | None
    grade_level: str | None
    version: int
    status: str
    source_ocr_job_id: UUID | None
    processing_job_id: UUID | None
    superseded_by_document_id: UUID | None
    created_at: datetime


class UploadDocumentMetadataSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=300)
    subject: str | None = None
    grade_level: str | None = None
