"""Unit tests for the Prompt Renderer + Template Validation
(`infrastructure.rendering.template_renderer`)."""

from uuid import uuid4

import pytest

from app.modules.ai_platform.domain.entities import PromptVariable
from app.modules.ai_platform.domain.exceptions import (
    InvalidPromptTemplateSyntaxError,
    UndeclaredTemplateVariableError,
)
from app.modules.ai_platform.infrastructure.rendering.template_renderer import (
    referenced_variable_names,
    render,
    validate_syntax,
    validate_variables_declared,
)


def _var(
    name: str, *, is_required: bool = True, default_value: str | None = None
) -> PromptVariable:
    return PromptVariable(
        prompt_version_id=uuid4(), name=name, is_required=is_required, default_value=default_value
    )


def test_validate_syntax_accepts_well_formed_template() -> None:
    validate_syntax("Hello {{ name }}, welcome to {{ subject }}.")


def test_validate_syntax_rejects_malformed_template() -> None:
    with pytest.raises(InvalidPromptTemplateSyntaxError):
        validate_syntax("Hello {{ name")


def test_referenced_variable_names_finds_every_reference() -> None:
    assert referenced_variable_names("{{ a }} and {{ b }} and {{ a }}") == {"a", "b"}


def test_validate_variables_declared_passes_when_all_declared() -> None:
    validate_variables_declared("{{ a }} {{ b }}", {"a", "b"})


def test_validate_variables_declared_raises_for_undeclared_variable() -> None:
    with pytest.raises(UndeclaredTemplateVariableError):
        validate_variables_declared("{{ a }} {{ typo }}", {"a"})


def test_render_substitutes_supplied_values() -> None:
    result = render("Hello {{ name }}!", [_var("name")], {"name": "World"})
    assert result.text == "Hello World!"
    assert result.missing_required == []
    assert result.warnings == []


def test_render_applies_default_value_when_not_supplied() -> None:
    result = render("Subject: {{ subject }}", [_var("subject", default_value="Math")], {})
    assert result.text == "Subject: Math"


def test_render_reports_missing_required_variable() -> None:
    result = render("Hello {{ name }}!", [_var("name")], {})
    assert result.missing_required == ["name"]
    assert result.text == ""


def test_render_warns_on_unknown_supplied_variable() -> None:
    result = render("Hello {{ name }}!", [_var("name")], {"name": "World", "extra": "ignored"})
    assert result.warnings == ["Unknown variable 'extra' ignored"]


def test_render_optional_variable_defaults_to_empty_string() -> None:
    result = render("Prefix: {{ note }}", [_var("note", is_required=False)], {})
    assert result.text == "Prefix: "
    assert result.missing_required == []
