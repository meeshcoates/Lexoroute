"""Regression tests for source merging semantics."""
from __future__ import annotations

from app.models.etymology import RawEtymologyResult
from app.services.graph_builder import build_graph
from app.services.sources.combined import _merge_edges
from tests.conftest import make_edge


def test_merge_edges_dedups_same_lemma_language_across_entries():
    river = make_edge(
        "bank",
        "Q1860",
        lang_code="en",
        node_id="wiktionary:en:bank#Etymology_1:en:bank",
        parent_id="wiktionary:en:bank#Etymology_1:fro:banque",
        source_entry_id="wiktionary:en:bank#Etymology_1",
        source="wiktionary",
    )
    finance = make_edge(
        "bank",
        "Q1860",
        lang_code="en",
        node_id="wiktionary:en:bank#Etymology_2:en:bank",
        parent_id="wiktionary:en:bank#Etymology_2:it:banca",
        source_entry_id="wiktionary:en:bank#Etymology_2",
        source="wiktionary",
    )
    parent1 = make_edge(
        "banque",
        "Q35222",
        lang_code="fro",
        node_id="wiktionary:en:bank#Etymology_1:fro:banque",
        source_entry_id="wiktionary:en:bank#Etymology_1",
        source="wiktionary",
    )
    parent2 = make_edge(
        "banca",
        "Q652",
        lang_code="it",
        node_id="wiktionary:en:bank#Etymology_2:it:banca",
        source_entry_id="wiktionary:en:bank#Etymology_2",
        source="wiktionary",
    )

    merged = _merge_edges([river, finance, parent1, parent2])
    graph = build_graph(RawEtymologyResult(edges=merged), word="bank")

    bank_nodes = [node for node in graph.nodes if node.lemma == "bank"]
    assert len(bank_nodes) == 1
    assert len(graph.edges) == 2


def test_merge_edges_preserves_multiple_parent_links_for_same_entry():
    child_a = make_edge(
        "word",
        "Q1860",
        lang_code="en",
        node_id="n:word",
        parent_id="n:parent-a",
        source_entry_id="entry:word",
        source="wiktionary",
    )
    child_b = make_edge(
        "word",
        "Q1860",
        lang_code="en",
        node_id="n:word",
        parent_id="n:parent-b",
        source_entry_id="entry:word",
        source="wikidata",
    )
    parent_a = make_edge("root-a", "Q150", lang_code="fr", node_id="n:parent-a")
    parent_b = make_edge("root-b", "Q188", lang_code="de", node_id="n:parent-b")

    merged = _merge_edges([child_a, child_b, parent_a, parent_b])
    child_links = [edge.parent_id for edge in merged if edge.node_id == "n:word"]

    assert sorted(child_links) == ["n:parent-a", "n:parent-b"]

    graph = build_graph(RawEtymologyResult(edges=merged), word="word")
    assert len([edge for edge in graph.edges if edge.source_id]) == 2
