"""Vector checksum and quality validation (design explanation §4):
computed once at generation time, before a vector is persisted or
upserted into Qdrant.
"""

import hashlib
import math
import struct

from app.modules.embedding.domain.constants import MINIMUM_VECTOR_NORM
from app.modules.embedding.domain.exceptions import DegenerateEmbeddingError


def compute_checksum(vector: list[float]) -> str:
    packed = struct.pack(f"{len(vector)}f", *vector)
    return hashlib.sha256(packed).hexdigest()


def compute_norm(vector: list[float]) -> float:
    return math.sqrt(sum(component * component for component in vector))


def validate_vector(vector: list[float], *, expected_dimension: int) -> float:
    """Return the vector's L2 norm if it passes the quality gate, else
    raise `DegenerateEmbeddingError`."""

    if len(vector) != expected_dimension:
        raise DegenerateEmbeddingError(
            f"Expected a {expected_dimension}-dimensional vector, got {len(vector)}"
        )
    if any(not math.isfinite(component) for component in vector):
        raise DegenerateEmbeddingError("Vector contains a NaN/Inf component")

    norm = compute_norm(vector)
    if norm < MINIMUM_VECTOR_NORM:
        raise DegenerateEmbeddingError(f"Vector norm {norm} is effectively zero")

    return norm
