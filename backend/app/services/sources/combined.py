import asyncio
import logging
import unicodedata

from app.models.etymology import RawEtymologyEdge
from app.services.sources.wikidata import WikidataSource
from app.services.sources.wiktionary import WiktionarySource

logger = logging.getLogger(__name__)

_wikidata = WikidataSource()
_wiktionary = WiktionarySource()


def _node_key(edge: RawEtymologyEdge) -> tuple[str, str]:
    lemma = unicodedata.normalize("NFKC", edge.lemma).casefold().strip()
    return edge.lang_qid, lemma


def _source_priority(edge: RawEtymologyEdge) -> tuple[int, int]:
    # Prefer nodes that carry ancestry; Wiktionary is usually better for
    # historical chains, while Wikidata contributes useful sibling/child links.
    has_parent = 0 if edge.parent_id is not None else 1
    source_rank = 0 if edge.source == "wiktionary" else 1
    return has_parent, source_rank


def _merge_edges(edges: list[RawEtymologyEdge]) -> list[RawEtymologyEdge]:
    if not edges:
        return []

    canonical_by_key: dict[tuple[str, str], RawEtymologyEdge] = {}
    id_to_key: dict[str, tuple[str, str]] = {}

    for edge in edges:
        key = _node_key(edge)
        id_to_key[edge.node_id] = key
        current = canonical_by_key.get(key)
        if current is None or _source_priority(edge) < _source_priority(current):
            canonical_by_key[key] = edge

    canonical_id_by_key = {key: edge.node_id for key, edge in canonical_by_key.items()}
    id_to_canonical_id = {
        node_id: canonical_id_by_key[key]
        for node_id, key in id_to_key.items()
    }

    merged_by_id: dict[str, RawEtymologyEdge] = {}
    seen_links: set[tuple[str, str | None]] = set()

    for key, canonical in canonical_by_key.items():
        equivalent_edges = [edge for edge in edges if _node_key(edge) == key]
        parent_id: str | None = None
        sources = sorted({edge.source for edge in equivalent_edges})

        for edge in sorted(equivalent_edges, key=_source_priority):
            if edge.parent_id is None:
                continue
            remapped_parent = id_to_canonical_id.get(edge.parent_id, edge.parent_id)
            if remapped_parent != canonical.node_id:
                parent_id = remapped_parent
                break

        merged_by_id[canonical.node_id] = RawEtymologyEdge(
            node_id=canonical.node_id,
            lemma=canonical.lemma,
            lang_qid=canonical.lang_qid,
            parent_id=parent_id,
            source="+".join(sources),
        )

    for edge in edges:
        node_id = id_to_canonical_id[edge.node_id]
        parent_id = id_to_canonical_id.get(edge.parent_id, edge.parent_id) if edge.parent_id else None
        if node_id == parent_id:
            continue

        link = (node_id, parent_id)
        if link in seen_links:
            continue
        seen_links.add(link)

        merged = merged_by_id[node_id]
        if merged.parent_id is None and parent_id is not None:
            merged_by_id[node_id] = merged.model_copy(update={"parent_id": parent_id})

    return list(merged_by_id.values())


class CombinedSource:
    """Runs Wikidata and Wiktionary concurrently and merges equivalent nodes."""

    async def fetch_edges(self, word: str, lang_code: str) -> list[RawEtymologyEdge]:
        results = await asyncio.gather(
            _wikidata.fetch_edges(word, lang_code),
            _wiktionary.fetch_edges(word, lang_code),
            return_exceptions=True,
        )

        wikidata_edges: list[RawEtymologyEdge] = results[0] if not isinstance(results[0], Exception) else []
        wiktionary_edges: list[RawEtymologyEdge] = results[1] if not isinstance(results[1], Exception) else []

        if isinstance(results[0], Exception):
            logger.warning("Wikidata source failed: %s", results[0])
        if isinstance(results[1], Exception):
            logger.warning("Wiktionary source failed: %s", results[1])

        edges = _merge_edges([*wiktionary_edges, *wikidata_edges])

        logger.info(
            "CombinedSource: merged wiktionary (%d nodes) and wikidata (%d nodes) into %d nodes",
            len(wiktionary_edges),
            len(wikidata_edges),
            len(edges),
        )
        return edges
