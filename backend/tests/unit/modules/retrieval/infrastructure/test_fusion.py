"""Unit tests for Reciprocal Rank Fusion."""

from uuid import uuid4

from app.modules.retrieval.infrastructure.fusion import reciprocal_rank_fusion


def test_single_list_preserves_order_by_score() -> None:
    a, b, c = uuid4(), uuid4(), uuid4()
    fused = reciprocal_rank_fusion([[a, b, c]])
    assert fused[a] > fused[b] > fused[c]


def test_agreement_across_lists_outranks_a_single_list_top_rank() -> None:
    a, b = uuid4(), uuid4()
    # `a` is rank 1 in the first list only; `b` is rank 2 in both lists —
    # RRF should reward `b`'s cross-method agreement.
    fused = reciprocal_rank_fusion([[a, b], [b]])
    assert fused[b] > fused[a]


def test_empty_lists_produce_empty_fusion() -> None:
    assert reciprocal_rank_fusion([[], []]) == {}


def test_chunk_absent_from_a_list_still_gets_a_score_from_the_other() -> None:
    a, b = uuid4(), uuid4()
    fused = reciprocal_rank_fusion([[a], [b]])
    assert a in fused
    assert b in fused
