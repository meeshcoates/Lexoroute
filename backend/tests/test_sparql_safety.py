"""Tests for SPARQL injection safety (Phase 1e fix).

Bugs locked down:
- word containing " or backslash or newline was interpolated raw into a SPARQL string literal
- lang_code was not validated before appearing in a SPARQL language tag (@<code>)
"""
from __future__ import annotations

import pytest

from app.services.sources.wikidata import _sparql_literal, _validate_lang_code


# ---------------------------------------------------------------------------
# _sparql_literal
# ---------------------------------------------------------------------------

def test_sparql_literal_escapes_double_quote():
    assert _sparql_literal('say "hello"') == r'say \"hello\"'


def test_sparql_literal_escapes_backslash():
    assert _sparql_literal("a\\b") == "a\\\\b"


def test_sparql_literal_escapes_newline():
    assert _sparql_literal("line1\nline2") == "line1\\nline2"


def test_sparql_literal_escapes_carriage_return():
    assert _sparql_literal("a\rb") == "a\\rb"


def test_sparql_literal_leaves_braces_intact():
    # Python str.format() does NOT re-scan substituted values, so braces in the
    # word pass through verbatim — no doubling needed or correct.
    assert _sparql_literal("{x}") == "{x}"


def test_sparql_literal_plain_word_unchanged():
    assert _sparql_literal("salt") == "salt"


def test_sparql_literal_unicode_preserved():
    # Arabic / accented text must pass through unmodified (no stripping, no folding)
    assert _sparql_literal("ملح") == "ملح"
    assert _sparql_literal("Salz") == "Salz"


def test_sparql_literal_injection_sequence():
    # A classic SPARQL injection attempt
    payload = '"@en . OPTIONAL { ?x ?y ?z } # '
    escaped = _sparql_literal(payload)
    # After escaping, the double-quote is neutralised
    assert '\\"' in escaped
    # Curly braces are passed through verbatim (no doubling — str.format() won't re-scan)
    assert "{" in escaped
    assert "}" in escaped


# ---------------------------------------------------------------------------
# _validate_lang_code
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("code", [
    "en", "fr", "de", "ar", "zh", "ja",
    "en-US", "gem-pro", "ine-pro", "ar-cls", "la-vul", "fa-ira",
])
def test_validate_lang_code_accepts_valid(code: str):
    assert _validate_lang_code(code) == code


@pytest.mark.parametrize("bad", [
    "",              # empty
    "e",             # too short (< 2 chars)
    'en"',           # quote — direct injection into @lang tag
    "en\nfr",        # newline
    "../../etc",     # path traversal
    "en fr",         # space
    "a" * 9,         # primary subtag too long (> 8 chars)
    "en-",           # trailing hyphen
    "-en",           # leading hyphen
])
def test_validate_lang_code_rejects_invalid(bad: str):
    with pytest.raises(ValueError, match="Invalid BCP-47"):
        _validate_lang_code(bad)


# ---------------------------------------------------------------------------
# Integration: fetch_edges returns [] for bad lang_code (no crash, no query)
# ---------------------------------------------------------------------------

async def test_fetch_edges_returns_empty_for_invalid_lang_code(monkeypatch):
    """A malformed lang_code must short-circuit before any SPARQL call."""
    from app.services.sources.wikidata import WikidataSource

    called = []

    async def _mock_query(*args, **kwargs):
        called.append(args)
        return []

    monkeypatch.setattr("app.services.sources.wikidata.sparql_client.query", _mock_query)

    src = WikidataSource()
    result = await src.fetch_edges("salt", 'en"--inject')
    assert result.edges == []
    assert called == [], "No SPARQL query should fire for an invalid lang_code"
