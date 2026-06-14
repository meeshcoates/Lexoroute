"""Phase 2 tests — query-scoped snapshots and schema_version gates.

Tests here run without a live Neo4j instance. They verify:
  - GRAPH_SCHEMA_VERSION is correctly set to 2 (Phase-3 persistence bump)
  - Settings fields are present with correct defaults
  - Family endpoint serves the on-the-fly atlas (200), 503 without a translator
  - V2 endpoint still serves data when cache is unavailable
  - shares_ancestry returns False when bypass_legacy_cache is True
  - store_graph/get_graph interfaces match GraphResponse shape

Neo4j-dependent round-trip tests (store_graph → get_graph) are omitted
here because no Neo4j URI is available in the test environment. They are
validated manually against a live database.
"""
from __future__ import annotations

import pytest

from app.config import Settings
from app.services.graph_cache import GRAPH_SCHEMA_VERSION


# ---------------------------------------------------------------------------
# Constants and settings
# ---------------------------------------------------------------------------

def test_graph_schema_version_is_two():
    # Phase 3 bumped this to 2 so v1 snapshots (which lack IPA / translit /
    # gloss / confidence / events) are ignored rather than served as a
    # divergent cache hit.
    assert GRAPH_SCHEMA_VERSION == 2


def test_settings_has_graph_schema_version():
    s = Settings()
    assert s.graph_schema_version == 2


def test_settings_bypass_legacy_cache_defaults_false():
    s = Settings()
    assert s.bypass_legacy_cache is False


def test_settings_enable_expansion_defaults_false():
    """Roadmap 1e: background expansion stays OFF during Phases 1–3.

    The legacy expansion path writes no-`mode` Query/ConceptGroup nodes (which
    violate the Phase-2 NODE KEY constraints) and synthetic label nodes. It must
    not run by default until Phase 4 re-enables mode-tagged expansion.

    Asserts the *code* default (ignoring any local .env) so a stray
    ENABLE_EXPANSION=true can't make the unsafe default pass silently.
    """
    s = Settings(_env_file=None)
    assert s.enable_expansion is False


# ---------------------------------------------------------------------------
# GraphCache.shares_ancestry bypassed when bypass_legacy_cache is True
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_shares_ancestry_returns_false_when_bypassed(monkeypatch):
    """shares_ancestry must return False immediately when bypass_legacy_cache is on.

    This prevents stale v1 canonical nodes from generating false cognate hits
    while the database still contains pre-Phase-2 data.
    """
    from unittest.mock import AsyncMock, MagicMock
    import app.services.graph_cache as gc_module

    # Patch settings so bypass_legacy_cache = True for this test.
    mock_settings = MagicMock()
    mock_settings.bypass_legacy_cache = True
    monkeypatch.setattr(gc_module, "settings", mock_settings)

    from app.services.graph_cache import GraphCache
    cache = GraphCache.__new__(GraphCache)
    result = await cache.shares_ancestry("salt", "en", "Salz", "de", "combined")
    assert result is False


@pytest.mark.asyncio
async def test_store_graph_is_noop_when_bypassed(monkeypatch):
    """store_graph must be a no-op when bypass_legacy_cache is True."""
    from unittest.mock import MagicMock
    import app.services.graph_cache as gc_module

    mock_settings = MagicMock()
    mock_settings.bypass_legacy_cache = True
    monkeypatch.setattr(gc_module, "settings", mock_settings)

    from app.models.etymology import GraphResponse
    from app.services.graph_cache import GraphCache
    cache = GraphCache.__new__(GraphCache)
    # Should return None (no-op) without touching _driver
    result = await cache.store_graph(
        "salt", "en", "combined",
        GraphResponse(word="salt", nodes=[], edges=[], root_ids=[], node_count=0),
    )
    assert result is None


@pytest.mark.asyncio
async def test_get_graph_returns_none_when_bypassed(monkeypatch):
    """get_graph must return None when bypass_legacy_cache is True."""
    from unittest.mock import MagicMock
    import app.services.graph_cache as gc_module

    mock_settings = MagicMock()
    mock_settings.bypass_legacy_cache = True
    monkeypatch.setattr(gc_module, "settings", mock_settings)

    from app.services.graph_cache import GraphCache
    cache = GraphCache.__new__(GraphCache)
    result = await cache.get_graph("salt", "en", "combined")
    assert result is None


# ---------------------------------------------------------------------------
# get_family_v2 is disabled (serves nothing) until Phase 4
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_family_v2_returns_none():
    """get_family_v2 must NOT read legacy tree data; it serves nothing in Phase 2.

    The method previously fell back to self.get() (HAS_ROOT/DERIVED_FROM tree),
    which would re-serve the polluted v1 cache. It now returns None unconditionally
    until Phase 4 supplies a native graph-aware family renderer.
    """
    from app.services.graph_cache import GraphCache
    cache = GraphCache.__new__(GraphCache)  # no driver — proves no DB call is made
    result = await cache.get_family_v2("salt", "en", "combined")
    assert result is None


def test_family_endpoint_serves_atlas(monkeypatch):
    """Phase 4: /api/etymology/family computes the Translation Atlas on the fly
    (200 with entries), no longer reading the legacy ConceptGroup cache."""
    from fastapi.testclient import TestClient
    from app.main import app
    from app.models.etymology import EtymologyNode, EtymologyResponse, FamilyEntry, FamilyResponse
    import app.routers.etymology as ety

    async def _fake_atlas(word, lang, src, translator, target_langs):
        return FamilyResponse(
            entries=[FamilyEntry(
                lang="de", is_primary=False,
                data=EtymologyResponse(
                    word="Salz",
                    root=EtymologyNode(
                        id="n", lemma="Salz", language="German", language_qid="Q188",
                        coordinates=None, era=None, source="test",
                    ),
                    node_count=1,
                ),
            )],
            status="done",
        )

    monkeypatch.setattr(ety, "_get_translator", lambda _req: object())
    monkeypatch.setattr(ety, "build_atlas", _fake_atlas)
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/etymology/family", params={"word": "salt", "lang": "en", "source": "combined"})
    assert resp.status_code == 200
    assert resp.json()["entries"][0]["lang"] == "de"


def test_family_endpoint_503_without_translator(monkeypatch):
    """No translation engine configured → 503 (atlas needs translations)."""
    from fastapi.testclient import TestClient
    from app.main import app
    import app.routers.etymology as ety

    monkeypatch.setattr(ety, "_get_translator", lambda _req: None)
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/etymology/family", params={"word": "salt", "lang": "en", "source": "combined"})
    assert resp.status_code == 503


# ---------------------------------------------------------------------------
# GraphCache.get_graph_cache helper
# ---------------------------------------------------------------------------

def test_get_graph_cache_returns_none_when_not_configured():
    """When neo4j is not configured, app.state has no graph_cache attribute."""
    from unittest.mock import MagicMock
    from app.services.graph_cache import get_graph_cache

    request = MagicMock()
    del request.app.state.graph_cache  # ensure attribute absent
    request.app.state = MagicMock(spec=[])  # no attributes at all
    assert get_graph_cache(request) is None


# ---------------------------------------------------------------------------
# GRAPH_SCHEMA_VERSION is reflected in settings constant
# ---------------------------------------------------------------------------

def test_graph_schema_version_matches_settings():
    s = Settings()
    assert GRAPH_SCHEMA_VERSION == s.graph_schema_version


# ---------------------------------------------------------------------------
# Phase 3: snapshot (de)serialization helpers — the field contract that keeps a
# cache HIT identical to the originating fetch. (The Cypher property-name glue
# between write and read is only covered by a live store→get round-trip.)
# ---------------------------------------------------------------------------

def test_snapshot_helpers_roundtrip_phase3_fields():
    from app.models.etymology import (
        DerivationComponent, DerivationEvent, GraphEdge, GraphNode, GraphResponse,
    )
    from app.services.graph_cache import (
        _events_to_json, _graph_from_snapshot, _snap_edge_props, _snap_node_props,
    )

    ar_node = GraphNode(
        id="n-milh", lemma="ملح", language="Arabic", language_qid="Q13955",
        lang_code="ar", coordinates=(30.0, 40.0), era=-500, source="wiktextract",
        ipa="/malħ/", transliteration="milḥ", gloss="salt", confidence=1.0,
    )
    proto_node = GraphNode(
        id="n-proto", lemma="milḥ-", language="Proto-Semitic", language_qid=None,
        lang_code="sem-pro", coordinates=None, era=-3750, source="wiktextract",
        confidence=0.7,
    )
    edge = GraphEdge(
        source_id="n-milh", target_id="n-proto", relation="inherited",
        citation=None, source="wiktextract", confidence=0.7,
    )
    event = DerivationEvent(
        result_id="n-milh",
        components=[DerivationComponent(node_id="n-proto", role="stem", order=0)],
        relation="compound", source="wiktextract", confidence=0.9,
    )
    graph = GraphResponse(
        word="ملح", nodes=[ar_node, proto_node], edges=[edge],
        root_ids=["n-proto"], node_count=2, events=[event],
    )

    # WRITE side carries the Phase-3 fields.
    node_props = _snap_node_props(ar_node, is_root=False)
    assert node_props["ipa"] == "/malħ/"
    assert node_props["transliteration"] == "milḥ"
    assert node_props["gloss"] == "salt"
    assert node_props["confidence"] == 1.0
    edge_props = _snap_edge_props(edge, "q-1")
    assert edge_props["source"] == "wiktextract"
    assert edge_props["confidence"] == 0.7

    # Rebuild from the read-side row shapes get_graph materializes.
    root_set = set(graph.root_ids)
    node_rows = []
    for n in graph.nodes:
        sn = _snap_node_props(n, is_root=n.id in root_set)
        nid = sn.pop("node_id")  # node id is the EtymNode's, not a rel prop
        node_rows.append({"sn": sn, "node_id": nid})
    edge_rows = [{
        "source_id": e.source_id, "target_id": e.target_id,
        "relation": e.relation, "citation": e.citation,
        "source": e.source, "confidence": e.confidence,
    } for e in graph.edges]

    rebuilt = _graph_from_snapshot("ملح", node_rows, edge_rows, _events_to_json(graph.events))

    ar = next(n for n in rebuilt.nodes if n.id == "n-milh")
    assert (ar.ipa, ar.transliteration, ar.gloss) == ("/malħ/", "milḥ", "salt")
    assert next(n for n in rebuilt.nodes if n.id == "n-proto").confidence == 0.7
    assert rebuilt.root_ids == ["n-proto"]
    assert rebuilt.edges[0].source == "wiktextract"
    assert rebuilt.edges[0].confidence == 0.7
    assert len(rebuilt.events) == 1
    assert rebuilt.events[0].result_id == "n-milh"
    assert rebuilt.events[0].components[0].node_id == "n-proto"


def test_graph_from_snapshot_tolerates_missing_phase3_fields():
    """A pre-Phase-3 row (no confidence/source/events) still rebuilds with defaults."""
    from app.services.graph_cache import _graph_from_snapshot

    node_rows = [{
        "sn": {"lemma": "x", "language": "English", "source_str": "wiktionary"},
        "node_id": "n1",
    }]
    g = _graph_from_snapshot("x", node_rows, [], None)
    assert g.nodes[0].confidence == 1.0
    assert g.nodes[0].ipa is None
    assert g.events == []
