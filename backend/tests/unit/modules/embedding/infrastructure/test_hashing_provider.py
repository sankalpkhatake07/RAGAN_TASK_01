"""Unit tests for `HashingEmbeddingProvider` — real feature-hashing, no
network/model download required."""

import math

from app.modules.embedding.infrastructure.providers.hashing import HashingEmbeddingProvider


async def test_embed_returns_one_vector_per_text_with_correct_dimension() -> None:
    provider = HashingEmbeddingProvider(dimension=64)

    vectors = await provider.embed(["hello world", "another sentence"])

    assert len(vectors) == 2
    assert all(len(vector) == 64 for vector in vectors)


async def test_embed_is_deterministic() -> None:
    provider = HashingEmbeddingProvider(dimension=64)

    first = await provider.embed(["deterministic text"])
    second = await provider.embed(["deterministic text"])

    assert first == second


async def test_embed_normalizes_to_unit_length() -> None:
    provider = HashingEmbeddingProvider(dimension=64)

    [vector] = await provider.embed(["some reasonably long piece of text to hash"])

    norm = math.sqrt(sum(component * component for component in vector))
    assert math.isclose(norm, 1.0, abs_tol=1e-6)


async def test_embed_of_empty_text_is_the_zero_vector() -> None:
    provider = HashingEmbeddingProvider(dimension=32)

    [vector] = await provider.embed([""])

    assert vector == [0.0] * 32


async def test_different_texts_produce_different_vectors() -> None:
    provider = HashingEmbeddingProvider(dimension=64)

    [first, second] = await provider.embed(["algebra chapter one", "geometry chapter two"])

    assert first != second
