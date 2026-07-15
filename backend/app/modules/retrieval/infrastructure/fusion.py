"""Reciprocal Rank Fusion (design explanation §2) — combines two
independently-ranked candidate lists (dense, sparse) into one fused
ranking without needing the two legs' raw scores to share a scale.
"""

from uuid import UUID

from app.modules.retrieval.domain.constants import RRF_K


def reciprocal_rank_fusion(ranked_lists: list[list[UUID]], *, k: int = RRF_K) -> dict[UUID, float]:
    """`ranked_lists` is one or more lists of `chunk_id`, each already
    ordered best-first by its own scoring method. Returns `{chunk_id:
    fused_score}`, higher is better — a chunk appearing near the top of
    multiple lists outranks one appearing only in a single list, even at
    rank 1 there, since RRF rewards *agreement* across retrieval methods.
    """

    fused: dict[UUID, float] = {}
    for ranked_list in ranked_lists:
        for rank, chunk_id in enumerate(ranked_list, start=1):
            fused[chunk_id] = fused.get(chunk_id, 0.0) + 1.0 / (k + rank)
    return fused
