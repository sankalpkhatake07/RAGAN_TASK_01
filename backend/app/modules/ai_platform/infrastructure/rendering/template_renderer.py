"""Prompt Renderer + Template Validation (design explanation — Template
Engine: Jinja2). Infrastructure, not domain: Jinja2 is a templating
library, not a swappable adapter behind a port — nothing else in this
codebase needs a second rendering-engine implementation, the same
"no real second implementation, no port" reasoning `ChunkerPort` was
explicitly rejected for in Milestone 5.
"""

from dataclasses import dataclass, field

import jinja2
from jinja2 import meta

from app.modules.ai_platform.domain.entities import PromptVariable
from app.modules.ai_platform.domain.exceptions import (
    InvalidPromptTemplateSyntaxError,
    UndeclaredTemplateVariableError,
)

_ENV = jinja2.Environment(autoescape=False)  # noqa: S701 — plain text prompts, not HTML


def validate_syntax(body: str) -> None:
    """Raises `InvalidPromptTemplateSyntaxError` if `body` doesn't parse
    as Jinja2 — called at `PromptVersion` registration time, before
    persistence, so a malformed template can never be saved."""

    try:
        _ENV.parse(body)
    except jinja2.TemplateSyntaxError as exc:
        raise InvalidPromptTemplateSyntaxError(f"Invalid template syntax: {exc}") from exc


def referenced_variable_names(body: str) -> set[str]:
    """Every variable name `body` actually references (`jinja2.meta`'s
    own standard AST-introspection API, not hand-rolled regex)."""

    ast = _ENV.parse(body)
    return meta.find_undeclared_variables(ast)


def validate_variables_declared(body: str, declared_names: set[str]) -> None:
    """Raises `UndeclaredTemplateVariableError` for any variable the
    template body references but that isn't declared among the
    version's `PromptVariable` rows — catches a typo'd `{{ qustion }}`
    at registration time, not at render time in front of a real
    request."""

    referenced = referenced_variable_names(body)
    undeclared = referenced - declared_names
    if undeclared:
        raise UndeclaredTemplateVariableError(
            f"Template references undeclared variable(s): {sorted(undeclared)}"
        )


@dataclass(frozen=True, slots=True)
class RenderedPrompt:
    text: str
    missing_required: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    estimated_tokens: int = 0


_CHARACTERS_PER_TOKEN_ESTIMATE = 4.0


def render(body: str, variables: list[PromptVariable], values: dict[str, str]) -> RenderedPrompt:
    """Renders `body` against `values`, applying each declared
    variable's default when the caller didn't supply one. Missing
    required variables (no supplied value, no default) are reported in
    `missing_required` rather than raised — the caller (`PreviewPrompt
    UseCase`) decides whether that's fatal. Unknown variables passed in
    `values` but not declared by the template are tolerated and
    surfaced as `warnings` rather than rejected."""

    declared_names = {v.name for v in variables}
    missing_required: list[str] = []
    render_context: dict[str, str] = {}

    for variable in variables:
        if variable.name in values:
            render_context[variable.name] = values[variable.name]
        elif variable.default_value is not None:
            render_context[variable.name] = variable.default_value
        elif variable.is_required:
            missing_required.append(variable.name)
        else:
            render_context[variable.name] = ""

    warnings = [
        f"Unknown variable {name!r} ignored" for name in values if name not in declared_names
    ]

    template = _ENV.from_string(body)
    text = template.render(**render_context) if not missing_required else ""
    estimated_tokens = max(1, round(len(text) / _CHARACTERS_PER_TOKEN_ESTIMATE))

    return RenderedPrompt(
        text=text,
        missing_required=missing_required,
        warnings=warnings,
        estimated_tokens=estimated_tokens,
    )
