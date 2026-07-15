"""Unit tests for checksum computation and vector quality validation."""

import pytest

from app.modules.embedding.domain.exceptions import DegenerateEmbeddingError
from app.modules.embedding.infrastructure.vector_quality import (
    compute_checksum,
    compute_norm,
    validate_vector,
)


def test_compute_checksum_is_deterministic() -> None:
    vector = [0.1, 0.2, 0.3]
    assert compute_checksum(vector) == compute_checksum(list(vector))


def test_compute_checksum_differs_for_different_vectors() -> None:
    assert compute_checksum([0.1, 0.2]) != compute_checksum([0.2, 0.1])


def test_compute_norm() -> None:
    assert compute_norm([3.0, 4.0]) == 5.0


def test_validate_vector_accepts_a_healthy_vector() -> None:
    norm = validate_vector([3.0, 4.0], expected_dimension=2)
    assert norm == 5.0


def test_validate_vector_rejects_wrong_dimension() -> None:
    with pytest.raises(DegenerateEmbeddingError, match="dimensional"):
        validate_vector([1.0, 2.0], expected_dimension=3)


def test_validate_vector_rejects_nan() -> None:
    with pytest.raises(DegenerateEmbeddingError, match="NaN"):
        validate_vector([float("nan"), 1.0], expected_dimension=2)


def test_validate_vector_rejects_infinite_component() -> None:
    with pytest.raises(DegenerateEmbeddingError, match="NaN"):
        validate_vector([float("inf"), 1.0], expected_dimension=2)


def test_validate_vector_rejects_zero_vector() -> None:
    with pytest.raises(DegenerateEmbeddingError, match="zero"):
        validate_vector([0.0, 0.0], expected_dimension=2)
