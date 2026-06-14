"""Builds a canonical DAG (GraphResponse) from raw etymology edges.

Phase 1c: deterministic node IDs via blake2b, cycle logging, root detection.
"""
from __future__ import annotations

import hashlib
import json
import logging
import unicodedata

from app.data.language_coords import LANGUAGE_COORDS
from app.data.language_registry import LANGUAGE_REGISTRY
from app.models.etymology import (
    EtymologyNode,
    GraphEdge,
    GraphNode,
    GraphResponse,
    RawEtymologyEdge,
    RawEtymologyResult,
)
from app.services import tree_builder

logger = logging.getLogger(__name__)


def _canonical_id(edge: RawEtymologyEdge) -> str:
    """Deterministic blake2b node identity.

    Uses lang_code when available; falls back to QID-based sentinel so nodes
    from Wikidata-only chains still get a stable id.
    """
    lemma_identity = unicodedata.normalize("NFC", edge.lemma).strip()
    canonical_lang_key = edge.lang_code or f"und-qid-{edge.lang_qid}"
    entry_key = f"entry:{edge.source_entry_id}" if edge.source_entry_id else "entry:none"
    payload = json.dumps(
        {
            "lemma_identity": lemma_identity,
            "canonical_lang_key": canonical_lang_key,
            "sense_key": "sense:none",
            "stage_key": "stage:none",
            "entry_key": entry_key,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.blake2b(payload.encode("utf-8"), digest_size=16).hexdigest()


def _resolve_metadata(edge: RawEtymologyEdge) -> tuple[str, tuple[float, float] | None, int | None]:
    """Return (language_name, coordinates, era) for an edge node."""
    if edge.lang_code:
        entry = LANGUAGE_REGISTRY.get(edge.lang_code)
        if entry:
            coords = (entry.lat, entry.lng) if entry.lat is not None else None
            return entry.name, coords, entry.era

    info = LANGUAGE_COORDS.get(edge.lang_qid)
    if info:
        return info.name, (info.lat, info.lng), info.era

    return edge.lang_qid, None, None


def _has_cycle(edges: list[RawEtymologyEdge]) -> bool:
    """DFS cycle detection on the raw node_id graph. Logs cycles, does not drop edges."""
    children: dict[str, list[str]] = {}
    for edge in edges:
        if edge.parent_id:
            children.setdefault(edge.parent_id, []).append(edge.node_id)

    visited: set[str] = set()
    stack: set[str] = set()

    def dfs(node: str) -> bool:
        if node in stack:
            logger.warning("graph_builder: cycle detected at node %r", node)
            return True
        if node in visited:
            return False
        visited.add(node)
        stack.add(node)
        for child in children.get(node, []):
            if dfs(child):
                return True
        stack.discard(node)
        return False

    all_nodes = {e.node_id for e in edges}
    found = False
    for node in all_nodes:
        if node not in visited:
            if dfs(node):
                found = True
    return found


def build_graph(result: RawEtymologyResult, word: str = "") -> GraphResponse:
    """Build a canonical DAG from raw etymology edges."""
    edges = result.edges
    if not edges:
        return GraphResponse(
            word=word,
            nodes=[],
            edges=[],
            root_ids=[],
            node_count=0,
            diagnostics=list(result.diagnostics),
        )

    _has_cycle(edges)  # log cycles but do not drop edges

    # Referential completeness: every parent_id must resolve to a node.
    # Log and record diagnostics for dangling references; do not drop edges.
    node_ids_in_edges = {e.node_id for e in edges}
    diagnostics: list[str] = list(result.diagnostics)
    for edge in edges:
        if edge.parent_id and edge.parent_id not in node_ids_in_edges:
            msg = f"dangling_parent: {edge.node_id!r} → {edge.parent_id!r} (parent has no node)"
            logger.warning("graph_builder: %s", msg)
            diagnostics.append(msg)

    # Map old raw node_id → canonical id
    id_map: dict[str, str] = {e.node_id: _canonical_id(e) for e in edges}

    # Build GraphNode for each unique canonical id
    graph_nodes: dict[str, GraphNode] = {}
    for edge in edges:
        cid = id_map[edge.node_id]
        if cid in graph_nodes:
            continue
        lang_name, coords, era = _resolve_metadata(edge)
        graph_nodes[cid] = GraphNode(
            id=cid,
            lemma=edge.lemma,
            language=lang_name,
            language_qid=edge.lang_qid,
            lang_code=edge.lang_code,
            coordinates=coords,
            era=era,
            source=edge.source,
        )

    # Build GraphEdge list (source → target = child → parent)
    graph_edges: list[GraphEdge] = []
    seen_edge_pairs: set[tuple[str, str]] = set()
    for edge in edges:
        if edge.parent_id is None:
            continue
        src_cid = id_map[edge.node_id]
        tgt_cid = id_map.get(edge.parent_id)
        if tgt_cid is None:
            continue
        if src_cid == tgt_cid:
            continue
        pair = (src_cid, tgt_cid)
        if pair in seen_edge_pairs:
            continue
        seen_edge_pairs.add(pair)
        graph_edges.append(GraphEdge(
            source_id=src_cid,
            target_id=tgt_cid,
            relation=edge.relation,
            citation=edge.citation,
        ))

    # Root ids = canonical ids that are not a source_id of any edge (no parent)
    child_set = {ge.source_id for ge in graph_edges}
    root_ids = [cid for cid in graph_nodes if cid not in child_set]

    return GraphResponse(
        word=word,
        nodes=list(graph_nodes.values()),
        edges=graph_edges,
        root_ids=root_ids,
        node_count=len(graph_nodes),
        diagnostics=diagnostics,
    )


def project_tree(result: RawEtymologyResult) -> EtymologyNode | None:
    """Tree projection of a RawEtymologyResult for the legacy endpoint."""
    return tree_builder.build_tree(result.edges)
