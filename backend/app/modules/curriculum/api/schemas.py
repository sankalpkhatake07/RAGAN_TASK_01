from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CreateNodeRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    node_type: str = Field(pattern="^(subject|chapter|topic)$")
    parent_id: UUID | None = None
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    order_index: int = 0


class UpdateNodeRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    order_index: int = 0


class CurriculumNodeResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    node_type: str
    parent_id: UUID | None
    name: str
    description: str | None
    order_index: int
    created_at: datetime
