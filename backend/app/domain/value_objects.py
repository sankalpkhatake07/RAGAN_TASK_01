"""Small, immutable value objects shared across the domain and API layers.

These wrap primitive values (a UUID string) with the validation and
equality semantics of a value object, per DDD convention, without pulling
in any business concept — business-specific value objects (e.g., a grade
level, a subject code) belong to the module that owns that concept.
"""

from dataclasses import dataclass
from uuid import UUID

from app.shared.utils.id_utils import generate_entity_id


@dataclass(frozen=True, slots=True)
class CorrelationId:
    """A validated correlation identifier (API_SPEC.md §1).

    Client-supplied or server-generated; propagated across every internal
    service call and echoed in the response envelope and structured logs.
    """

    value: UUID

    def __str__(self) -> str:
        return str(self.value)

    @classmethod
    def new(cls) -> "CorrelationId":
        return cls(value=generate_entity_id())

    @classmethod
    def parse(cls, raw: str) -> "CorrelationId":
        """Parse a client-supplied correlation ID string.

        Raises `ValueError` (mapped to `400` by the API-layer exception
        handler) if the supplied value is not a valid UUID, rather than
        silently accepting an arbitrary string as a correlation ID.
        """

        return cls(value=UUID(raw))
