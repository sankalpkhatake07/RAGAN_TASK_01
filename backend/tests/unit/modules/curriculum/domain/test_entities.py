from uuid import uuid4

import pytest

from app.modules.curriculum.domain.entities import CurriculumNode
from app.modules.curriculum.domain.enums import CurriculumNodeType
from app.modules.curriculum.domain.exceptions import InvalidParentNodeTypeError


def test_subject_with_no_parent_is_valid() -> None:
    node = CurriculumNode(node_type=CurriculumNodeType.SUBJECT, name="Math", created_by=uuid4())
    node.validate_parent_type(None)  # does not raise


def test_subject_with_a_parent_is_invalid() -> None:
    node = CurriculumNode(
        node_type=CurriculumNodeType.SUBJECT, parent_id=uuid4(), name="Math", created_by=uuid4()
    )
    with pytest.raises(InvalidParentNodeTypeError):
        node.validate_parent_type(CurriculumNodeType.CHAPTER)


def test_chapter_requires_subject_parent() -> None:
    node = CurriculumNode(
        node_type=CurriculumNodeType.CHAPTER,
        parent_id=uuid4(),
        name="Algebra",
        created_by=uuid4(),
    )
    node.validate_parent_type(CurriculumNodeType.SUBJECT)  # does not raise
    with pytest.raises(InvalidParentNodeTypeError):
        node.validate_parent_type(CurriculumNodeType.TOPIC)


def test_topic_requires_chapter_parent() -> None:
    node = CurriculumNode(
        node_type=CurriculumNodeType.TOPIC,
        parent_id=uuid4(),
        name="Quadratics",
        created_by=uuid4(),
    )
    node.validate_parent_type(CurriculumNodeType.CHAPTER)  # does not raise
    with pytest.raises(InvalidParentNodeTypeError):
        node.validate_parent_type(CurriculumNodeType.SUBJECT)


def test_chapter_with_no_parent_is_invalid() -> None:
    node = CurriculumNode(node_type=CurriculumNodeType.CHAPTER, name="Algebra", created_by=uuid4())
    with pytest.raises(InvalidParentNodeTypeError):
        node.validate_parent_type(None)


def test_update_changes_fields() -> None:
    node = CurriculumNode(node_type=CurriculumNodeType.SUBJECT, name="Math", created_by=uuid4())
    node.update(name="Mathematics", description="Core subject", order_index=1)
    assert node.name == "Mathematics"
    assert node.description == "Core subject"
    assert node.order_index == 1
