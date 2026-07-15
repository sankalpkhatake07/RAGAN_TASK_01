"""Unit tests for the re-ranker adapters."""

from app.modules.retrieval.infrastructure.rerankers.cross_encoder import CrossEncoderReRanker
from app.modules.retrieval.infrastructure.rerankers.lexical_overlap import LexicalOverlapReRanker


async def test_lexical_overlap_scores_exact_match_highest() -> None:
    reranker = LexicalOverlapReRanker()
    scores = await reranker.score(
        "photosynthesis in plants", ["photosynthesis in plants", "completely unrelated text"]
    )
    assert scores[0] > scores[1]


async def test_lexical_overlap_is_bounded_between_zero_and_one() -> None:
    reranker = LexicalOverlapReRanker()
    scores = await reranker.score("some query text", ["a candidate", "", "some query text exactly"])
    assert all(0.0 <= s <= 1.0 for s in scores)


async def test_lexical_overlap_empty_query_returns_zero_scores() -> None:
    reranker = LexicalOverlapReRanker()
    scores = await reranker.score("", ["anything", "something else"])
    assert scores == [0.0, 0.0]


async def test_cross_encoder_returns_zero_scores_when_disabled() -> None:
    reranker = CrossEncoderReRanker(enabled=False)
    scores = await reranker.score("query", ["a", "b", "c"])
    assert scores == [0.0, 0.0, 0.0]
