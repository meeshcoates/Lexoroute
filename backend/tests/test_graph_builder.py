"""Tests for graph_builder.py (Phase 1c).

Locks down: DAG construction, canonical node identity, cycle logging,
root_ids detection, multi-parent deduplication.
"""
from __future__ import annotations

import pytest

from app.models.etymology import RawEtymologyResult
from app.services.graph_builder import build_graph, _canonical_id
from tests.conftest import make_edge


# ---------------------------------------------------------------------------
# _canonical_id — deterministic blake2b identity
# ---------------------------------------------------------------------------

def test_canonical_id_same_lemma_and_lang_code():
    e1 = make_edge("salt", "Q1860", lang_code="en")
    e2 = make_edge("salt", "Q1860", lang_code="en")
    assert _canonical_id(e1) == _canonical_id(e2)


def test_canonical_id_differs_by_lemma():
    e1 = make_edge("salt", "Q1860", lang_code="en")
    e2 = make_edge("Salt", "Q1860", lang_code="en")
    assert _canonical_id(e1) != _canonical_id(e2), "NFC case is preserved in identity"


def test_canonical_id_uses_lang_code_over_qid():
    """Two edges with same lang_code but different QID get same id (lang_code wins)."""
    e1 = make_edge("salz", "Q188", lang_code="de")
    e2 = make_edge("salz", "Q999", lang_code="de")
    assert _canonical_id(e1) == _canonical_id(e2)


def test_canonical_id_falls_back_to_qid_sentinel():
    """Edge with no lang_code uses und-qid-{qid} sentinel."""
    e = make_edge("salt", "Q1860")
    cid = _canonical_id(e)
    assert isinstance(cid, str) and len(cid) == 32


def test_canonical_id_nfc_normalization():
    import unicodedata

    nfc = unicodedata.normalize("NFC", "é")
    nfd = unicodedata.normalize("NFD", "é")
    e_nfc = make_edge(nfc, "Q150", lang_code="fr")
    e_nfd = make_edge(nfd, "Q150", lang_code="fr")
    assert _canonical_id(e_nfc) == _canonical_id(e_nfd), "NFC normalization must unify NFC/NFD"


# ---------------------------------------------------------------------------
# build_graph — basic DAG construction
# ---------------------------------------------------------------------------

def test_build_graph_empty():
    result = build_graph(RawEtymologyResult(edges=[], diagnostics=["source warning"]))
    assert result.nodes == []
    assert result.edges == []
    assert result.root_ids == []
    assert result.node_count == 0
    assert result.diagnostics == ["source warning"]


def test_build_graph_single_node():
    edge = make_edge("salt", "Q1860", lang_code="en")
    result = build_graph(RawEtymologyResult(edges=[edge]), word="salt")
    assert result.node_count == 1
    assert result.word == "salt"
    assert len(result.root_ids) == 1
    assert result.edges == []


def test_build_graph_linear_chain():
    """en → ang → gem-pro produces 3 nodes, 2 edges, 1 root."""
    e_en = make_edge("salt", "Q1860", lang_code="en",
                     node_id="wiktionary:en:salt", parent_id="wiktionary:ang:sealt")
    e_ang = make_edge("sealt", "Q42365", lang_code="ang",
                      node_id="wiktionary:ang:sealt", parent_id="wiktionary:gem-pro:saltą")
    e_gmp = make_edge("saltą", "Q35219", lang_code="gem-pro",
                      node_id="wiktionary:gem-pro:saltą")

    result = build_graph(RawEtymologyResult(edges=[e_en, e_ang, e_gmp]), word="salt")
    assert result.node_count == 3
    assert len(result.edges) == 2
    assert len(result.root_ids) == 1
    # Root is the node with no parent edge — gem-pro
    root_node = next(n for n in result.nodes if n.id == result.root_ids[0])
    assert root_node.lemma == "saltą"


def test_build_graph_root_ids():
    """Nodes with no parent edge are roots."""
    e1 = make_edge("word", "Q1860", lang_code="en", node_id="n1", parent_id="n2")
    e2 = make_edge("wort", "Q188", lang_code="de", node_id="n2")
    result = build_graph(RawEtymologyResult(edges=[e1, e2]))
    assert len(result.root_ids) == 1


def test_build_graph_deduplicates_edges():
    """Duplicate (source, target) pairs produce only one GraphEdge."""
    e1 = make_edge("salt", "Q1860", lang_code="en",
                   node_id="n:en:salt", parent_id="n:ang:sealt")
    e2 = make_edge("salt", "Q1860", lang_code="en",
                   node_id="n:en:salt", parent_id="n:ang:sealt")
    e3 = make_edge("sealt", "Q42365", lang_code="ang", node_id="n:ang:sealt")
    result = build_graph(RawEtymologyResult(edges=[e1, e2, e3]))
    assert len(result.edges) == 1


def test_build_graph_word_passed_through():
    e = make_edge("salt", "Q1860", lang_code="en")
    result = build_graph(RawEtymologyResult(edges=[e]), word="salt")
    assert result.word == "salt"


def test_build_graph_cycle_logged_not_raised(caplog):
    """A cycle must be logged but must NOT raise an exception."""
    import logging

    e1 = make_edge("a", "Q1", lang_code="x1", node_id="n1", parent_id="n2")
    e2 = make_edge("b", "Q2", lang_code="x2", node_id="n2", parent_id="n1")

    with caplog.at_level(logging.WARNING, logger="app.services.graph_builder"):
        result = build_graph(RawEtymologyResult(edges=[e1, e2]))

    assert "cycle" in caplog.text.lower(), "Cycle must be logged at WARNING"
    # Both nodes should still appear
    assert result.node_count == 2


def test_build_graph_node_coordinates():
    """A node with a known lang_code in LANGUAGE_REGISTRY gets coordinates."""
    e = make_edge("salt", "Q1860", lang_code="en")
    result = build_graph(RawEtymologyResult(edges=[e]))
    node = result.nodes[0]
    assert node.coordinates is not None
    assert node.language == "English"


def test_build_graph_graph_edge_relation():
    """relation field on RawEtymologyEdge passes through to GraphEdge."""
    e_child = make_edge("borrow", "Q1860", lang_code="en",
                        node_id="n:en:borrow", parent_id="n:fr:bref",
                        relation="borrowed")
    e_parent = make_edge("bref", "Q150", lang_code="fr", node_id="n:fr:bref")
    result = build_graph(RawEtymologyResult(edges=[e_child, e_parent]))
    ge = result.edges[0]
    assert ge.relation == "borrowed"


def test_build_graph_exposes_dangling_parent_diagnostics(caplog):
    """Dangling parents must be visible to clients, not only logger output."""
    import logging

    e = make_edge("orphan", "Q1860", lang_code="en", node_id="n:orphan", parent_id="n:missing")

    with caplog.at_level(logging.WARNING, logger="app.services.graph_builder"):
        result = build_graph(RawEtymologyResult(edges=[e], diagnostics=["source warning"]))

    assert "dangling_parent" in caplog.text
    assert result.diagnostics == [
        "source warning",
        "dangling_parent: 'n:orphan' → 'n:missing' (parent has no node)",
    ]
