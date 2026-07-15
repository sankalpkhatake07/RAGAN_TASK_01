"""Resolves the configured `ReRankerPort` — mirrors
`app.modules.embedding.infrastructure.providers.provider_factory`.
"""

from app.core.config import Settings
from app.modules.retrieval.domain.ports.reranker import ReRankerPort
from app.modules.retrieval.infrastructure.rerankers.cross_encoder import CrossEncoderReRanker
from app.modules.retrieval.infrastructure.rerankers.lexical_overlap import LexicalOverlapReRanker


def build_reranker(settings: Settings) -> ReRankerPort:
    if settings.retrieval_cross_encoder_enabled:
        return CrossEncoderReRanker(
            model_id=settings.retrieval_cross_encoder_model_id, enabled=True
        )
    return LexicalOverlapReRanker()
