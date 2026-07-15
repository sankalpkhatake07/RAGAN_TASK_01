"""Unit tests for `hash_request` — deterministic cache-key hashing,
mirrors `retrieval.infrastructure.retrieval_cache`'s `hash_query` test
pattern."""

from app.modules.llm_gateway.domain.enums import MessageRole
from app.modules.llm_gateway.domain.value_objects import LLMGenerationRequest, LLMMessage
from app.modules.llm_gateway.infrastructure.response_cache import hash_request


def _request(content: str = "hello", temperature: float = 0.0) -> LLMGenerationRequest:
    return LLMGenerationRequest(
        messages=(LLMMessage(role=MessageRole.USER, content=content),),
        model="gpt-4o",
        temperature=temperature,
    )


def test_hash_request_is_deterministic() -> None:
    key_a = hash_request("v1", _request())
    key_b = hash_request("v1", _request())
    assert key_a == key_b


def test_hash_request_differs_for_different_messages() -> None:
    key_a = hash_request("v1", _request("hello"))
    key_b = hash_request("v1", _request("goodbye"))
    assert key_a != key_b


def test_hash_request_differs_for_different_model_version() -> None:
    key_a = hash_request("v1", _request())
    key_b = hash_request("v2", _request())
    assert key_a != key_b


def test_hash_request_differs_for_different_temperature() -> None:
    key_a = hash_request("v1", _request(temperature=0.0))
    key_b = hash_request("v1", _request(temperature=0.5))
    assert key_a != key_b
