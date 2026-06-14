"""Tests for word-case preservation (Phase 1e fix).

Bugs locked down:
- router lowercased every word before passing to etymology sources, corrupting
  German (Salz→salz), Arabic (ملح→fine), capitalised Old English, etc.
- combined._node_key used casefold(), merging e.g. German 'Salz' and 'salz'
  into one canonical node.
"""
from __future__ import annotations

import pytest

from tests.conftest import make_edge


# ---------------------------------------------------------------------------
# combined._node_key — NFC only, no casefold
# ---------------------------------------------------------------------------

def test_node_key_preserves_case():
    from app.services.sources.combined import _node_key

    upper = make_edge("Salz", "Q188")
    lower = make_edge("salz", "Q188")
    assert _node_key(upper) != _node_key(lower), \
        "_node_key must not casefold: 'Salz' and 'salz' are distinct lemmas"


def test_node_key_preserves_arabic_diacritics():
    from app.services.sources.combined import _node_key

    with_vowels = make_edge("مِلْح", "Q13955")
    without_vowels = make_edge("ملح", "Q13955")
    assert _node_key(with_vowels) != _node_key(without_vowels), \
        "Vocalized and unvocalized Arabic forms must be distinct nodes"


def test_node_key_applies_nfc():
    import unicodedata
    from app.services.sources.combined import _node_key

    # NFD and NFC for the same logical character must produce the same key
    nfc_form = unicodedata.normalize("NFC", "é")
    nfd_form = unicodedata.normalize("NFD", "é")
    assert nfc_form != nfd_form  # sanity check that they're different byte sequences

    edge_nfc = make_edge(nfc_form, "Q150")
    edge_nfd = make_edge(nfd_form, "Q150")
    assert _node_key(edge_nfc) == _node_key(edge_nfd), \
        "NFC normalisation should unify NFC/NFD variants into one key"


def test_node_key_uses_lang_qid_not_source():
    from app.services.sources.combined import _node_key

    e1 = make_edge("salt", "Q1860", source="wikidata")
    e2 = make_edge("salt", "Q1860", source="wiktionary")
    assert _node_key(e1) == _node_key(e2), \
        "Two edges for the same lemma+lang from different sources share one key"


# ---------------------------------------------------------------------------
# Wiktionary parser — _parse_chain preserves input word case
# ---------------------------------------------------------------------------

def test_parse_chain_preserves_input_word_case():
    """The first edge's lemma must match the word as passed (no lowercasing)."""
    from app.services.sources.wiktionary import _parse_chain

    wikitext = (
        "==German==\n"
        "===Etymology===\n"
        "From {{inh|de|gmh|salz}}.\n"
    )
    edges = _parse_chain("Salz", "de", wikitext)
    assert edges, "Should parse at least one edge"
    root_edge = next(e for e in edges if e.parent_id is None or True)
    # The first edge (the searched word itself) must keep the capital S
    assert edges[0].lemma == "Salz", f"Expected 'Salz', got {edges[0].lemma!r}"


def test_parse_chain_preserves_arabic_case():
    """Arabic word passed in should appear in the first edge unmodified."""
    from app.services.sources.wiktionary import _parse_chain

    wikitext = (
        "==Arabic==\n"
        "===Etymology===\n"
        "From {{inh|ar|ar-cls|ملح}}.\n"
    )
    edges = _parse_chain("ملح", "ar", wikitext)
    assert edges, "Should parse at least one edge"
    assert edges[0].lemma == "ملح"


# ---------------------------------------------------------------------------
# Router integration — word reaches source with case preserved
# ---------------------------------------------------------------------------

async def test_enable_expansion_gate_blocks_atlas_expansion(monkeypatch):
    """When enable_expansion=False, expand_word must never be called."""
    from app.config import Settings
    from fastapi.testclient import TestClient
    from app.main import app

    import app.routers.etymology as ety_router
    monkeypatch.setattr(ety_router, "settings", Settings(enable_expansion=False))

    expansion_called = []

    async def _mock_expand_word(*args, **kwargs):
        expansion_called.append(args)

    monkeypatch.setattr(
        "app.services.expansion.expand_word",
        _mock_expand_word,
        raising=False,
    )

    client = TestClient(app, raise_server_exceptions=False)
    client.get("/api/etymology", params={"word": "salt", "lang": "en", "source": "combined"})
    assert expansion_called == [], "expand_word must not be called when enable_expansion=False"


async def test_v1_records_recent_search_via_v2(monkeypatch):
    """The v1 /api/etymology endpoint records the search on the mode-keyed v2
    Query node (record_search_v2).

    Phase 3 retired the legacy tree cache (get / store / record_search), whose
    mode-less Query writes violated the query_unique_v2 NODE KEY and silently
    failed. /recent must keep updating via the schema-consistent v2 record.
    """
    from fastapi.testclient import TestClient
    from app.main import app
    from app.models.etymology import EtymologyNode, EtymologyResponse

    recorded: list[tuple] = []

    _fake_result = EtymologyResponse(
        word="salt",
        root=EtymologyNode(
            id="test:Q1860:salt",
            lemma="salt",
            language="English",
            language_qid="Q1860",
            coordinates=None,
            era=None,
            source="test",
        ),
        node_count=1,
    )

    async def _mock_get_etymology(word, lang_code, source):
        return _fake_result

    monkeypatch.setattr("app.routers.etymology.get_etymology", _mock_get_etymology)

    class _FakeCache:
        # The legacy get/store/record_search are gone; only record_search_v2 fires.
        async def record_search_v2(self, word, lang, source, mode="etymology"):
            recorded.append((word, lang, source))

    monkeypatch.setattr(
        "app.routers.etymology.get_graph_cache",
        lambda _req: _FakeCache(),
    )

    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/etymology", params={"word": "salt", "lang": "en", "source": "combined"})
    assert resp.status_code == 200
    assert recorded == [("salt", "en", "combined")], \
        "v1 must record the search via record_search_v2"


async def test_v2_records_recent_search(monkeypatch):
    """The v2 endpoint must record recent searches because the UI no longer
    issues a legacy request for non-LLM sources.
    """
    from fastapi.testclient import TestClient
    from app.main import app
    from app.models.etymology import RawEtymologyResult

    recorded: list[tuple[str, str, str]] = []

    async def _mock_fetch_edges(self, word: str, lang_code: str, sense: str | None = None):
        return RawEtymologyResult(edges=[
            make_edge(
                word,
                "Q1860",
                lang_code=lang_code,
                node_id=f"test:{lang_code}:{word}",
                source="test",
            )
        ])

    class _FakeCache:
        # Phase 2: v2 uses store_graph and record_search_v2 (not store/record_search).
        async def get_graph(self, *a, **kw):
            return None  # cache miss → fall through to the source fetch

        async def store_graph(self, *a, **kw):
            pass

        async def record_search_v2(self, word, lang, source, mode="etymology"):
            recorded.append((word, lang, source))

        async def should_expand(self, *a, **kw):
            return False

    monkeypatch.setattr(
        "app.services.sources.combined.CombinedSource.fetch_edges",
        _mock_fetch_edges,
    )
    monkeypatch.setattr(
        "app.routers.etymology.get_graph_cache",
        lambda _req: _FakeCache(),
    )

    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/etymology/v2", params={"word": "Salz", "lang": "en", "source": "combined"})

    assert resp.status_code == 200
    assert recorded == [("Salz", "en", "combined")]


async def test_v2_records_recent_search_on_cache_hit(monkeypatch):
    """A v2 cache HIT must still record the recent search and must NOT re-fetch.

    Regression: the cache-hit path returned the cached graph before calling
    record_search_v2, so repeated searches stopped updating /recent.
    """
    from fastapi.testclient import TestClient
    from app.main import app
    from app.models.etymology import GraphNode, GraphResponse

    recorded: list[tuple[str, str, str]] = []
    fetch_calls: list[str] = []

    async def _mock_fetch_edges(self, word: str, lang_code: str, sense: str | None = None):
        fetch_calls.append(word)
        raise AssertionError("source must not be fetched on a cache hit")

    cached_graph = GraphResponse(
        word="Salz",
        nodes=[GraphNode(id="n1", lemma="Salz", language="German", source="test")],
        edges=[],
        root_ids=["n1"],
        node_count=1,
    )

    class _FakeCache:
        async def get_graph(self, *a, **kw):
            return cached_graph  # cache hit

        async def store_graph(self, *a, **kw):
            raise AssertionError("store_graph must not run on a cache hit")

        async def record_search_v2(self, word, lang, source, mode="etymology"):
            recorded.append((word, lang, source))

        async def should_expand(self, *a, **kw):
            return False

    monkeypatch.setattr(
        "app.services.sources.combined.CombinedSource.fetch_edges",
        _mock_fetch_edges,
    )
    monkeypatch.setattr(
        "app.routers.etymology.get_graph_cache",
        lambda _req: _FakeCache(),
    )

    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/etymology/v2", params={"word": "Salz", "lang": "en", "source": "combined"})

    assert resp.status_code == 200
    assert resp.json()["word"] == "Salz"
    assert fetch_calls == [], "source must not be fetched when the snapshot is cached"
    assert recorded == [("Salz", "en", "combined")], "cache hit must still record the search"


async def test_router_passes_word_with_original_case(monkeypatch):
    """The etymology router must NOT lowercase the word before calling fetch_edges."""
    from fastapi.testclient import TestClient
    from app.main import app

    received: list[str] = []

    from app.models.etymology import RawEtymologyResult

    async def _mock_fetch_edges(self, word: str, lang_code: str, sense: str | None = None):
        received.append(word)
        return RawEtymologyResult(edges=[])

    monkeypatch.setattr(
        "app.services.sources.combined.CombinedSource.fetch_edges",
        _mock_fetch_edges,
    )
    monkeypatch.setattr(
        "app.services.sources.wikidata.WikidataSource.fetch_edges",
        _mock_fetch_edges,
    )
    monkeypatch.setattr(
        "app.services.sources.wiktionary.WiktionarySource.fetch_edges",
        _mock_fetch_edges,
    )

    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/etymology", params={"word": "Salz", "lang": "de", "source": "combined"})
    # Even a 404 is acceptable here (no result returned from mock); what matters
    # is that the source received the capitalised word.
    assert received, "fetch_edges should have been called"
    assert received[0] == "Salz", \
        f"Router must not lowercase the word; got {received[0]!r}"
