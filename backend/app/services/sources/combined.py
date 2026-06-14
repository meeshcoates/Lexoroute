import asyncio
import logging
import unicodedata

from app.config import settings
from app.models.etymology import RawEtymologyEdge, RawEtymologyResult
from app.services.sources.wikidata import WikidataSource
from app.services.sources.wiktextract import WiktextractSource
from app.services.sources.wiktionary import WiktionarySource

logger = logging.getLogger(__name__)

_wikidata = WikidataSource()
_wiktionary = WiktionarySource()
_wiktextract = WiktextractSource()


def _node_key(edge: RawEtymologyEdge) -> tuple[str, str, str]:
    # NFC only: preserve case and diacritics so distinct lexemes are never merged.
    # Prefer lang_code over lang_qid so distinct stages sharing a QID (e.g. la vs
    # la-lat both → Q397) are not collapsed. Fall back to lang_qid for sources that
    # cannot supply a reliable lang_code (e.g. Wikidata + ambiguous QID). Include
    # source_entry_id so homographs from distinct entries remain distinct.
    lemma = unicodedata.normalize("NFC", edge.lemma).strip()
    return edge.lang_code or edge.lang_qid or "und", lemma, edge.source_entry_id or "entry:none"


def _source_priority(edge: RawEtymologyEdge) -> tuple[int, int]:
    # Prefer nodes that carry ancestry; Wiktionary is usually better for
    # historical chains, while Wikidata contributes useful sibling/child links.
    has_parent = 0 if edge.parent_id is not None else 1
    source_rank = 0 if edge.source == "wiktionary" else 1
    return has_parent, source_rank


def _merge_edges(edges: list[RawEtymologyEdge]) -> list[RawEtymologyEdge]:
    if not edges:
        return []

    canonical_by_key: dict[tuple[str, str, str], RawEtymologyEdge] = {}
    id_to_key: dict[str, tuple[str, str, str]] = {}
    sources_by_key: dict[tuple[str, str, str], set[str]] = {}

    for edge in edges:
        key = _node_key(edge)
        id_to_key[edge.node_id] = key
        sources_by_key.setdefault(key, set()).add(edge.source)
        current = canonical_by_key.get(key)
        if current is None or _source_priority(edge) < _source_priority(current):
            canonical_by_key[key] = edge

    canonical_id_by_key = {key: edge.node_id for key, edge in canonical_by_key.items()}
    id_to_canonical_id = {
        node_id: canonical_id_by_key[key]
        for node_id, key in id_to_key.items()
    }

    best_edge_by_link: dict[tuple[tuple[str, str, str], str | None], RawEtymologyEdge] = {}
    sources_by_link: dict[tuple[tuple[str, str, str], str | None], set[str]] = {}
    for edge in edges:
        key = _node_key(edge)
        canonical = canonical_by_key[key]
        parent_id = id_to_canonical_id.get(edge.parent_id, edge.parent_id) if edge.parent_id else None
        if canonical.node_id == parent_id:
            continue

        link = (key, parent_id)
        sources_by_link.setdefault(link, set()).add(edge.source)
        current = best_edge_by_link.get(link)
        if current is None or _source_priority(edge) < _source_priority(current):
            best_edge_by_link[link] = edge

    for key, canonical in canonical_by_key.items():
        if not any(link_key == key for link_key, _ in best_edge_by_link):
            link = (key, None)
            best_edge_by_link[link] = canonical
            sources_by_link[link] = set(sources_by_key.get(key, {canonical.source}))

    keys_with_parent = {
        key for key, parent_id in best_edge_by_link
        if parent_id is not None
    }

    merged: list[RawEtymologyEdge] = []
    for (key, parent_id), best_edge in best_edge_by_link.items():
        if parent_id is None and key in keys_with_parent:
            continue
        canonical = canonical_by_key[key]
        sources = sorted(sources_by_link.get((key, parent_id), {best_edge.source}))
        merged.append(RawEtymologyEdge(
            node_id=canonical.node_id,
            lemma=canonical.lemma,
            lang_qid=canonical.lang_qid,
            lang_code=canonical.lang_code,
            relation=best_edge.relation,
            citation=best_edge.citation,
            source_entry_id=canonical.source_entry_id,
            parent_id=parent_id,
            source="+".join(sources),
        ))

    return merged


_EMPTY = RawEtymologyResult(edges=[])


class CombinedSource:
    """Runs the available sources concurrently and merges equivalent nodes.

    Wikidata + Wiktionary always run. Wiktextract joins only when enabled (and
    its local index exists) — otherwise it returns empty and contributes nothing,
    so the default configuration behaves exactly as before.

    Edges from all sources are merged on canonical identity (`_merge_edges`).
    Wiktextract's `nodes` (carrying IPA/translit/gloss + parent-only ancestors)
    and `events` (n-ary compounds) are passed through; the builder reconciles
    them with the merged edges via its node universe.
    """

    async def fetch_edges(
        self, word: str, lang_code: str, sense: str | None = None
    ) -> RawEtymologyResult:
        labels = ["wikidata", "wiktionary"]
        coros = [
            _wikidata.fetch_edges(word, lang_code),
            _wiktionary.fetch_edges(word, lang_code),
        ]
        if settings.wiktextract_enabled:
            labels.append("wiktextract")
            # Only Wiktextract carries sense data, so the sense selector goes here.
            coros.append(_wiktextract.fetch_edges(word, lang_code, sense))

        results = await asyncio.gather(*coros, return_exceptions=True)

        by_label: dict[str, RawEtymologyResult] = {}
        for label, res in zip(labels, results):
            if isinstance(res, Exception):
                logger.warning("%s source failed: %s", label, res)
                by_label[label] = _EMPTY
            else:
                by_label[label] = res

        wikidata_result = by_label["wikidata"]
        wiktionary_result = by_label["wiktionary"]
        wiktextract_result = by_label.get("wiktextract", _EMPTY)

        # Wiktionary first so it wins source-priority ties (better historical chains).
        edges = _merge_edges([
            *wiktionary_result.edges,
            *wiktextract_result.edges,
            *wikidata_result.edges,
        ])
        diagnostics = [
            *wiktionary_result.diagnostics,
            *wiktextract_result.diagnostics,
            *wikidata_result.diagnostics,
        ]

        logger.info(
            "CombinedSource: merged wiktionary (%d) + wiktextract (%d) + wikidata (%d) → %d edges",
            len(wiktionary_result.edges),
            len(wiktextract_result.edges),
            len(wikidata_result.edges),
            len(edges),
        )
        # Only Wiktextract emits referentially-complete nodes + n-ary events today.
        return RawEtymologyResult(
            edges=edges,
            nodes=wiktextract_result.nodes,
            events=wiktextract_result.events,
            diagnostics=diagnostics,
        )
