"""Unit tests for `hash_query` — deterministic cache-key hashing."""

from app.modules.retrieval.infrastructure.retrieval_cache import hash_query


def test_hash_query_is_deterministic() -> None:
    key_a = hash_query("photosynthesis", {"subject": "Biology"}, 10)
    key_b = hash_query("photosynthesis", {"subject": "Biology"}, 10)
    assert key_a == key_b


def test_hash_query_differs_for_different_filters() -> None:
    key_a = hash_query("photosynthesis", {"subject": "Biology"}, 10)
    key_b = hash_query("photosynthesis", {"subject": "Chemistry"}, 10)
    assert key_a != key_b


def test_hash_query_is_insensitive_to_filter_key_order() -> None:
    key_a = hash_query("q", {"a": 1, "b": 2}, 10)
    key_b = hash_query("q", {"b": 2, "a": 1}, 10)
    assert key_a == key_b


def test_hash_query_differs_for_different_top_k() -> None:
    key_a = hash_query("q", {}, 10)
    key_b = hash_query("q", {}, 20)
    assert key_a != key_b
