"""`HashingEmbeddingProvider` — the always-available floor provider
(design explanation §2), playing the role Tesseract plays for OCR.

Real feature-hashing ("the hashing trick": each token is hashed into a
signed bucket of a fixed-size vector, then L2-normalized) — an
established, legitimate lightweight embedding technique (Vowpal Wabbit,
scikit-learn's `HashingVectorizer` use the same idea), not a stub.
Deterministic, dependency-free, no network or model download required,
which is what makes the full indexing pipeline genuinely, end-to-end
testable in an environment with no live provider access.
"""

import hashlib
import math
import re

from app.modules.embedding.domain.enums import EmbeddingProvider
from app.modules.embedding.domain.ports.provider import EmbeddingProviderPort

_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9]+")


class HashingEmbeddingProvider(EmbeddingProviderPort):
    provider = EmbeddingProvider.HASHING

    def __init__(self, *, dimension: int = 384, model_id: str = "hashing-trick-v1") -> None:
        self.model_id = model_id
        self.dimension = dimension

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for token in _TOKEN_PATTERN.findall(text.lower()):
            digest = hashlib.sha256(token.encode()).digest()
            bucket = int.from_bytes(digest[:4], "big") % self.dimension
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[bucket] += sign

        norm = math.sqrt(sum(component * component for component in vector))
        if norm > 0:
            vector = [component / norm for component in vector]
        return vector
