"""`BuildCitationsUseCase` — the Citation Engine's one published entry
point. Pure orchestration of the three domain services (extract, resolve
references, score grounding); no I/O, no Unit of Work — this module owns
no persistence (see `domain.entities` module docstring).
"""

from app.application.use_case import UseCase
from app.modules.citation.application.dtos import (
    BuildCitationsRequest,
    BuildCitationsResponse,
    CitationResult,
)
from app.modules.citation.domain.citation_extractor import extract_citations
from app.modules.citation.domain.grounding import referenced_citations, score_grounding


class BuildCitationsUseCase(UseCase[BuildCitationsRequest, BuildCitationsResponse]):
    async def execute(self, request: BuildCitationsRequest) -> BuildCitationsResponse:
        citations = extract_citations(request.blocks)
        referenced = {c.chunk_id for c in referenced_citations(request.answer_text, citations)}
        grounding_score = score_grounding(request.answer_text, citations)

        results = [
            CitationResult(
                chunk_id=citation.chunk_id,
                excerpt=citation.excerpt,
                confidence=citation.confidence,
                chapter=citation.chapter,
                section=citation.section,
                page_number=citation.page_number,
                referenced=citation.chunk_id in referenced,
            )
            for citation in citations
        ]
        return BuildCitationsResponse(citations=results, grounding_score=grounding_score)
