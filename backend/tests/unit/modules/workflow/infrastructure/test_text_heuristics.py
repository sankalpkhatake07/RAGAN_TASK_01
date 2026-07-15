"""Unit tests for the deterministic (no-LLM) text heuristics backing
`question_classification`/`query_expansion`/`diagram_decision`."""

from app.modules.workflow.infrastructure.text_heuristics import (
    classify_intent,
    classify_subject,
    significant_keywords,
    tokenize,
)


def test_tokenize_lowercases_and_splits_alnum_tokens() -> None:
    assert tokenize("What is Newton's Second Law?") == [
        "what",
        "is",
        "newton",
        "s",
        "second",
        "law",
    ]


def test_tokenize_empty_string_returns_empty_list() -> None:
    assert tokenize("") == []


def test_significant_keywords_drops_stopwords_and_short_tokens() -> None:
    keywords = significant_keywords("What is the force acting on this object?")

    assert "the" not in keywords
    assert "is" not in keywords
    assert "force" in keywords
    assert "object" in keywords


def test_significant_keywords_deduplicates_preserving_order() -> None:
    keywords = significant_keywords("energy energy conservation of energy")

    assert keywords == ["energy", "conservation"]


def test_significant_keywords_respects_limit() -> None:
    text = "alpha bravo charlie delta echo foxtrot golf hotel india juliet"
    keywords = significant_keywords(text, limit=3)

    assert keywords == ["alpha", "bravo", "charlie"]


def test_classify_subject_detects_physics_keywords() -> None:
    tokens = set(tokenize("What is the relationship between force and acceleration?"))

    assert classify_subject(tokens) == "physics"


def test_classify_subject_detects_mathematics_keywords() -> None:
    tokens = set(tokenize("How do you find the derivative of a polynomial equation?"))

    assert classify_subject(tokens) == "mathematics"


def test_classify_subject_detects_chemistry_keywords() -> None:
    tokens = set(tokenize("Explain the reaction between an acid and a base compound"))

    assert classify_subject(tokens) == "chemistry"


def test_classify_subject_detects_biology_keywords() -> None:
    tokens = set(tokenize("Describe the role of dna and gene in a cell"))

    assert classify_subject(tokens) == "biology"


def test_classify_subject_returns_none_for_no_matching_keywords() -> None:
    tokens = set(tokenize("Please help me with my homework"))

    assert classify_subject(tokens) is None


def test_classify_subject_picks_the_subject_with_the_most_hits() -> None:
    # Two physics keywords ("force", "energy") outweigh one chemistry
    # keyword ("reaction").
    tokens = set(tokenize("What force and energy is released in this reaction"))

    assert classify_subject(tokens) == "physics"


def test_classify_intent_detects_definition() -> None:
    tokens = set(tokenize("What is the definition of momentum?"))

    assert classify_intent(tokens) == "definition"


def test_classify_intent_detects_explanation() -> None:
    tokens = set(tokenize("Why does the sky appear blue?"))

    assert classify_intent(tokens) == "explanation"


def test_classify_intent_detects_calculation() -> None:
    tokens = set(tokenize("Calculate the velocity of the ball"))

    assert classify_intent(tokens) == "calculation"


def test_classify_intent_detects_comparison() -> None:
    tokens = set(tokenize("State the difference between speed and velocity"))

    assert classify_intent(tokens) == "comparison"


def test_classify_intent_returns_none_when_no_intent_keyword_present() -> None:
    tokens = set(tokenize("Gravity acceleration momentum"))

    assert classify_intent(tokens) is None
