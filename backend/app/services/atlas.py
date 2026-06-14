"""Translation Atlas — the cross-language "world map" of a word (Phase 4).

Computed ON THE FLY: translate the searched word into the configured target
languages, fetch each translation's own etymology, and return them as family
entries. This deliberately avoids the legacy background-expansion / ConceptGroup
machinery (whose mode-less writes violate the Phase-2 NODE KEY constraints and
which stored synthetic label nodes as etymology). The trade-off is no
precompute/caching — acceptable for an experimental project, and the heavy
lifting parallelises.

The primary (searched) language is intentionally excluded: the map already shows
it via the main v2 graph, so the atlas layers only the *other* languages.
"""
from __future__ import annotations

import asyncio
import logging

from app.data.language_registry import LANGUAGE_REGISTRY
from app.models.etymology import EtymologyNode, EtymologyResponse, FamilyEntry, FamilyResponse
from app.services import graph_builder
from app.services.sources.base import EtymologySource
from app.services.translation.base import TranslationEngine

logger = logging.getLogger(__name__)

# Bounded so a wide atlas can't hammer Wikidata's rate limit or stall the request.
_MAX_CONCURRENCY = 8


def _count(node: EtymologyNode) -> int:
    return 1 + sum(_count(c) for c in node.children)


def _label_entry(candidate: str, target_lang: str) -> FamilyEntry | None:
    """A single map pin for the translated word when no etymology was traced.

    This restores the breadth of the old atlas (every language with a known
    translation appears) without storing synthetic *etymology* — the node is
    tagged source='label' and placed at its language's coordinates. Skipped only
    when the language has no coordinates to place it on."""
    entry = LANGUAGE_REGISTRY.get(target_lang)
    if entry is None or entry.lat is None:
        return None
    root = EtymologyNode(
        id=f"label:{target_lang}:{candidate}",
        lemma=candidate,
        language=entry.name,
        language_qid=entry.qid or target_lang,
        coordinates=(entry.lat, entry.lng),
        era=entry.era,
        source="label",
        children=[],
    )
    return FamilyEntry(
        lang=target_lang, is_primary=False,
        data=EtymologyResponse(word=candidate, root=root, node_count=1),
    )


async def _entry_for(
    source: EtymologySource, candidate: str, target_lang: str, sem: asyncio.Semaphore
) -> FamilyEntry | None:
    root: EtymologyNode | None = None
    async with sem:
        try:
            raw = await source.fetch_edges(candidate, target_lang)
            # graph_to_tree (not project_tree) so phonetics survive into popups.
            root = graph_builder.graph_to_tree(graph_builder.build_graph(raw, word=candidate))
        except Exception:
            logger.warning("atlas fetch failed: %s [%s]", candidate, target_lang, exc_info=True)
    if root is not None:
        return FamilyEntry(
            lang=target_lang,
            is_primary=False,
            data=EtymologyResponse(word=candidate, root=root, node_count=_count(root)),
        )
    # No etymology (or fetch failed): still pin the translated word on the map.
    return _label_entry(candidate, target_lang)


async def build_atlas(
    word: str,
    lang: str,
    source: EtymologySource,
    translator: TranslationEngine,
    target_langs: list[str],
) -> FamilyResponse:
    """Translate `word` into `target_langs` and trace each translation's origin.

    Returns a (possibly empty) FamilyResponse — never raises for "no results", so
    callers serve 200 with an empty atlas rather than triggering retry storms.
    """
    eligible = [l for l in target_langs if l != lang]
    try:
        candidates_by_lang = await translator.translate_bulk(word, lang, eligible)
    except Exception:
        logger.warning("atlas translation failed for %s [%s]", word, lang, exc_info=True)
        return FamilyResponse(entries=[], status="done")

    sem = asyncio.Semaphore(_MAX_CONCURRENCY)
    tasks = []
    for target_lang, candidates in candidates_by_lang.items():
        candidate = candidates[0] if candidates else None
        if not candidate or candidate.strip().lower() == word.strip().lower():
            continue
        tasks.append(_entry_for(source, candidate, target_lang, sem))

    results = await asyncio.gather(*tasks) if tasks else []
    entries = [e for e in results if e is not None]
    logger.info("atlas: %s [%s] → %d language entries", word, lang, len(entries))
    return FamilyResponse(entries=entries, status="done")
