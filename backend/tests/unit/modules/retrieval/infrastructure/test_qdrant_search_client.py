"""Unit tests for `QdrantSearchClient.build_filter` — pure logic, no
Qdrant server required."""

from uuid import uuid4

from app.modules.retrieval.domain.value_objects import RetrievalFilters
from app.modules.retrieval.infrastructure.qdrant_search_client import QdrantSearchClient


def test_build_filter_returns_none_for_no_filters() -> None:
    client = QdrantSearchClient(client=None)  # type: ignore[arg-type]
    assert client.build_filter(RetrievalFilters()) is None


def test_build_filter_includes_every_provided_field() -> None:
    client = QdrantSearchClient(client=None)  # type: ignore[arg-type]
    filters = RetrievalFilters(
        subject="Math",
        chapter="Algebra",
        topic="Linear Equations",
        grade="10",
        language="en",
        processing_job_id=uuid4(),
        version=1,
        tenant_id=uuid4(),
    )

    built = client.build_filter(filters)

    assert built is not None
    assert len(built.must) == 8


def test_build_filter_omits_unset_fields() -> None:
    client = QdrantSearchClient(client=None)  # type: ignore[arg-type]
    built = client.build_filter(RetrievalFilters(subject="Math"))

    assert built is not None
    assert len(built.must) == 1
