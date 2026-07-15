"""Unit tests for `BuildCitationsUseCase`."""

from uuid import uuid4

from app.modules.citation.application.dtos import BuildCitationsRequest, RetrievedBlockInput
from app.modules.citation.application.use_cases.citation_use_cases import BuildCitationsUseCase


async def test_build_citations_marks_referenced_and_scores_grounding() -> None:
    chunk_id = uuid4()
    block = RetrievedBlockInput(
        content="A derivative measures the rate of change of a function.",
        chunk_ids=[chunk_id],
        score=0.9,
        chapter="Calculus",
        section="Derivatives",
    )
    response = await BuildCitationsUseCase().execute(
        BuildCitationsRequest(
            answer_text="A derivative measures the rate of change.", blocks=[block]
        )
    )

    assert len(response.citations) == 1
    assert response.citations[0].chunk_id == chunk_id
    assert response.citations[0].referenced is True
    assert response.grounding_score > 0.0


async def test_build_citations_with_no_blocks_returns_empty_and_zero_score() -> None:
    response = await BuildCitationsUseCase().execute(
        BuildCitationsRequest(answer_text="An answer with nothing retrieved.", blocks=[])
    )
    assert response.citations == []
    assert response.grounding_score == 0.0
