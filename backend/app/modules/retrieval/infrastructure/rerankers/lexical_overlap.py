"""`LexicalOverlapReRanker` — the always-available floor re-ranker
(design explanation §4), playing the role `HashingEmbeddingProvider`
plays for embeddings.

Real token-overlap (Jaccard similarity between the query's and each
candidate's lowercased token sets) — a legitimate, if simple, lexical
relevance signal, not a stub. Deterministic, dependency-free, no model
download required.
"""

import re

from app.modules.retrieval.domain.ports.reranker import ReRankerPort

_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9]+")


def _tokenize(text: str) -> set[str]:
    return set(_TOKEN_PATTERN.findall(text.lower()))


class LexicalOverlapReRanker(ReRankerPort):
    async def score(self, query_text: str, candidates: list[str]) -> list[float]:
        query_tokens = _tokenize(query_text)
        if not query_tokens:
            return [0.0] * len(candidates)

        scores = []
        for candidate in candidates:
            candidate_tokens = _tokenize(candidate)
            if not candidate_tokens:
                scores.append(0.0)
                continue
            intersection = len(query_tokens & candidate_tokens)
            union = len(query_tokens | candidate_tokens)
            scores.append(intersection / union if union else 0.0)

        return scores
