import pytest

from app.retrieval.query_prep import (
    MAX_QUERY_CHARS,
    extract_tech_entities,
    sanitize_query,
    secondary_query,
)


def test_sanitize_rejects_blank():
    with pytest.raises(ValueError, match="blank"):
        sanitize_query("   \n\t ")


def test_sanitize_truncates_overlong():
    out = sanitize_query("word " * 3000)
    assert len(out) <= MAX_QUERY_CHARS


def test_sanitize_trims_and_keeps_normal():
    assert sanitize_query("  vitamin d  ") == "vitamin d"


def test_extracts_camel_snake_dotted_and_versions():
    entities = extract_tech_entities(
        "does InsertCancellation in memory_service handle app.config since v2.1.0?"
    )
    assert "InsertCancellation" in entities
    assert "memory_service" in entities
    assert "app.config" in entities
    assert "v2.1.0" in entities


def test_no_entities_in_plain_language():
    assert extract_tech_entities("what is the weather in Paris") == []


def test_secondary_query_strips_greeting_and_filler():
    second = secondary_query("Hi Jake, can you find the deployment runbook for staging?")
    assert second is not None
    assert "Hi" not in second
    assert "Jake" not in second
    assert "deployment" in second
    assert "runbook" in second


def test_secondary_query_none_when_nothing_changes():
    assert secondary_query("deployment runbook staging") is None
