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
    DerivationComponent,
    DerivationEvent,
    EtymologyNode,
    GraphEdge,
    GraphNode,
    GraphResponse,
    RawEtymologyEdge,
    RawEtymologyResult,
)
from app.services import tree_builder

logger = logging.getLogger(__name__)


def _canonical_id_fields(
    lemma: str,
    lang_code: str | None,
    lang_qid: str | None,
    source_entry_id: str | None,
) -> str:
    """Deterministic blake2b node identity from a node's defining fields.

    Provisional Phase-1/3 identity: (lemma_identity, canonical_lang_key,
    sense:none, stage:none, entry_key). NFC + trim only (no case/diacritic
    folding). Identity keys are never None (Neo4j NODE KEY rejects nulls).
    """
    lemma_identity = unicodedata.normalize("NFC", lemma).strip()
    if lang_code:
        canonical_lang_key = lang_code
    elif lang_qid:
        canonical_lang_key = f"und-qid-{lang_qid}"
    else:
        canonical_lang_key = "und-unknown"
    entry_key = f"entry:{source_entry_id}" if source_entry_id else "entry:none"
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


def _canonical_id(edge: RawEtymologyEdge) -> str:
    return _canonical_id_fields(edge.lemma, edge.lang_code, edge.lang_qid, edge.source_entry_id)


def _resolve_metadata(
    lang_code: str | None, lang_qid: str | None
) -> tuple[str, tuple[float, float] | None, int | None]:
    """Return (language_name, coordinates, era) for a node's lang fields."""
    if lang_code:
        entry = LANGUAGE_REGISTRY.get(lang_code)
        if entry:
            coords = (entry.lat, entry.lng) if entry.lat is not None else None
            return entry.name, coords, entry.era

    if lang_qid:
        info = LANGUAGE_COORDS.get(lang_qid)
        if info:
            return info.name, (info.lat, info.lng), info.era

    # Unknown code with no registry/coords entry: keep a display string (the code
    # or QID), no coordinates. Never return None — GraphNode.language is required.
    return (lang_code or lang_qid or "Unknown"), None, None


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
    """Build a canonical DAG from a RawEtymologyResult.

    The node set is the union of `result.nodes` (authoritative — carries lexical
    metadata and parent-only/terminal nodes that no edge names as a child) and
    the edge endpoints (so edge-only sources still work). Canonical IDs are
    byte-identical to the edge-only computation, so existing callers are stable.
    """
    edges = result.edges
    if not edges and not result.nodes:
        return GraphResponse(
            word=word, nodes=[], edges=[], root_ids=[], node_count=0,
            diagnostics=list(result.diagnostics),
        )

    _has_cycle(edges)  # log cycles but do not drop edges
    diagnostics: list[str] = list(result.diagnostics)

    # 1. Node universe: raw node_id → defining fields.
    universe: dict[str, dict] = {}

    def _seed(nid, *, lemma, lang_code, lang_qid, source_entry_id, source,
              kind="normal", confidence=1.0, ipa=None, transliteration=None, gloss=None):
        cur = universe.get(nid)
        if cur is None:
            universe[nid] = {
                "lemma": lemma, "lang_code": lang_code, "lang_qid": lang_qid,
                "source_entry_id": source_entry_id, "source": source,
                "kind": kind, "confidence": confidence,
                "ipa": ipa, "transliteration": transliteration, "gloss": gloss,
            }
        else:
            if cur["source"] is None:
                cur["source"] = source
            cur["ipa"] = cur["ipa"] or ipa
            cur["transliteration"] = cur["transliteration"] or transliteration
            cur["gloss"] = cur["gloss"] or gloss
            if cur["source_entry_id"] is None:
                cur["source_entry_id"] = source_entry_id

    # Authoritative node records first (carry IPA / translit / gloss / kind).
    for n in result.nodes:
        _seed(n.node_id, lemma=n.lemma, lang_code=n.lang_code, lang_qid=n.lang_qid,
              source_entry_id=n.source_entry_id, source=None, kind=n.kind,
              confidence=n.confidence, ipa=n.ipa,
              transliteration=n.transliteration, gloss=n.gloss)
    # Edge endpoints (edge-only sources; also supplies the node's source string).
    for e in edges:
        _seed(e.node_id, lemma=e.lemma, lang_code=e.lang_code, lang_qid=e.lang_qid,
              source_entry_id=e.source_entry_id, source=e.source)

    default_source = edges[0].source if edges else "wiktextract"

    # 2. Canonical id per raw node id.
    id_map: dict[str, str] = {
        nid: _canonical_id_fields(f["lemma"], f["lang_code"], f["lang_qid"], f["source_entry_id"])
        for nid, f in universe.items()
    }

    # Referential completeness: a parent_id must resolve to a known node.
    for edge in edges:
        if edge.parent_id and edge.parent_id not in universe:
            msg = f"dangling_parent: {edge.node_id!r} → {edge.parent_id!r} (parent has no node)"
            logger.warning("graph_builder: %s", msg)
            diagnostics.append(msg)

    # 3. GraphNode per unique canonical id (enrich metadata across raw ids).
    graph_nodes: dict[str, GraphNode] = {}
    for nid, f in universe.items():
        cid = id_map[nid]
        existing = graph_nodes.get(cid)
        if existing is None:
            lang_name, coords, era = _resolve_metadata(f["lang_code"], f["lang_qid"])
            graph_nodes[cid] = GraphNode(
                id=cid, lemma=f["lemma"], language=lang_name,
                language_qid=f["lang_qid"], lang_code=f["lang_code"],
                coordinates=coords, era=era,
                source=f["source"] or default_source,
                ipa=f["ipa"], transliteration=f["transliteration"],
                gloss=f["gloss"], confidence=f["confidence"],
            )
        else:
            existing.ipa = existing.ipa or f["ipa"]
            existing.transliteration = existing.transliteration or f["transliteration"]
            existing.gloss = existing.gloss or f["gloss"]

    # 4. GraphEdge list (source → target = child → parent).
    graph_edges: list[GraphEdge] = []
    seen_edge_pairs: set[tuple[str, str]] = set()
    for edge in edges:
        if edge.parent_id is None:
            continue
        src_cid = id_map.get(edge.node_id)
        tgt_cid = id_map.get(edge.parent_id)
        if src_cid is None or tgt_cid is None or src_cid == tgt_cid:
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
            source=edge.source,
        ))

    # 5. Remap n-ary derivation events onto canonical ids.
    graph_events: list[DerivationEvent] = []
    for ev in result.events:
        rid = id_map.get(ev.result_id)
        if rid is None:
            continue
        comps = [
            DerivationComponent(node_id=id_map[c.node_id], role=c.role, order=c.order)
            for c in ev.components if c.node_id in id_map
        ]
        if comps:
            graph_events.append(DerivationEvent(
                result_id=rid, components=comps, relation=ev.relation,
                source=ev.source, confidence=ev.confidence, citation=ev.citation,
            ))

    # Root ids = canonical ids that are not a source_id of any edge (no parent).
    child_set = {ge.source_id for ge in graph_edges}
    root_ids = [cid for cid in graph_nodes if cid not in child_set]

    return GraphResponse(
        word=word,
        nodes=list(graph_nodes.values()),
        edges=graph_edges,
        root_ids=root_ids,
        node_count=len(graph_nodes),
        events=graph_events,
        diagnostics=diagnostics,
    )


def project_tree(result: RawEtymologyResult) -> EtymologyNode | None:
    """Tree projection of a RawEtymologyResult for the legacy endpoint."""
    return tree_builder.build_tree(result.edges)


def graph_to_tree(graph: GraphResponse) -> EtymologyNode | None:
    """Project a built GraphResponse into an EtymologyNode tree.

    Unlike `project_tree` (which builds from raw edges and so loses lexical
    metadata), this carries IPA / transliteration / gloss from the reconciled
    GraphNodes — so atlas map popups show phonetics. Edge direction is
    child→parent (source_id→target_id); a cycle guard keeps it terminating.
    """
    if not graph.nodes:
        return None
    by_id = {n.id: n for n in graph.nodes}
    children: dict[str, list[str]] = {}
    for e in graph.edges:
        children.setdefault(e.target_id, []).append(e.source_id)

    def build(nid: str, seen: frozenset[str]) -> EtymologyNode | None:
        node = by_id.get(nid)
        if node is None:
            return None
        seen = seen | {nid}
        kids = [build(c, seen) for c in children.get(nid, []) if c not in seen]
        return EtymologyNode(
            id=node.id,
            lemma=node.lemma,
            language=node.language,
            language_qid=node.language_qid or node.lang_code or "und",
            coordinates=node.coordinates,
            era=node.era,
            source=node.source,
            ipa=node.ipa,
            transliteration=node.transliteration,
            gloss=node.gloss,
            children=[k for k in kids if k is not None],
        )

    root_id = graph.root_ids[0] if graph.root_ids else graph.nodes[0].id
    return build(root_id, frozenset())
