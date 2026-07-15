"""Pydantic response DTOs for the OCR API (`API_SPEC.md` §3).

`POST /ocr/jobs` takes `multipart/form-data`, not a JSON body — FastAPI's
`UploadFile`/`Form` route parameters handle that directly in `router.py`,
so there is no corresponding Pydantic *request* schema here; every
response is still a schema, per CODING_STANDARDS.md §16.
"""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class OCRJobResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    status: str
    source_file_type: str
    source_file_size_bytes: int
    hint_subject: str | None
    overall_confidence: Decimal | None
    language_detected: str | None
    engine_used: list[str]
    warnings: list[str]
    retry_count: int
    pages_total: int | None
    pages_completed: int
    is_cancelled: bool
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class OCRRegionResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    page_number: int
    region_type: str
    text: str | None
    bounding_box: tuple[float, float, float, float]
    confidence: Decimal
    reading_order: int
    engine_used: str


class OCRJobDetailResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job: OCRJobResponseSchema
    full_text: str | None
    regions: list[OCRRegionResponseSchema]
