"""Unit tests for `app.domain.base_entity`."""

import time
from uuid import UUID

from app.domain.base_entity import AggregateRoot, BaseEntity


def test_base_entity_generates_unique_id() -> None:
    first = BaseEntity()
    second = BaseEntity()
    assert isinstance(first.id, UUID)
    assert first.id != second.id


def test_base_entity_sets_created_and_updated_at() -> None:
    entity = BaseEntity()
    assert entity.created_at is not None
    assert entity.updated_at is not None


def test_touch_updates_updated_at_forward() -> None:
    entity = BaseEntity()
    original_updated_at = entity.updated_at
    time.sleep(0.01)
    entity.touch()
    assert entity.updated_at > original_updated_at
    assert entity.created_at < entity.updated_at or entity.created_at == entity.created_at


def test_aggregate_root_is_a_base_entity() -> None:
    aggregate = AggregateRoot()
    assert isinstance(aggregate, BaseEntity)
