from __future__ import annotations

import asyncio
import logging

from app.data.language_coords import LANGUAGE_COORDS
from app.models.etymology import EtymologyNode, EtymologyResponse
from app.services.etymology_service import get_etymology
from app.services.graph_cache import GraphCache
from app.services.sources.combined import CombinedSource
from app.services.sources.wikidata import WikidataSource
from app.services.sources.wiktionary import WiktionarySource, _LANG_QID
from app.services.translation.base import TranslationEngine

log = logging.getLogger(__name__)

_SOURCES = {
    "combined": CombinedSource(),
    "wikidata": WikidataSource(),
    "wiktionary": WiktionarySource(),
}

# Max concurrent etymology fetches during expansion — keeps Wikidata rate limit safe
_MAX_CONCURRENCY = 4


def _single_node_response(lemma: str, lang_code: str) -> EtymologyResponse | None:
    """Build a 1-node tree for a word whose etymology we can't trace.

    Atlas mode shows the word in *every* language; when Wiktionary has no
    etymology chain (common for African / East Asian entries on the English
    Wiktionary), we still place the modern word on the map at its language's
    coordinates rather than dropping it entirely."""
    qid = _LANG_QID.get(lang_code)
    if not qid:
        return None
    info = LANGUAGE_COORDS.get(qid)
    node = EtymologyNode(
        id=f"synthetic:{lang_code}:{lemma}",
        lemma=lemma,
        language=info.name if info else lang_code,
        language_qid=qid,
        coordinates=(info.lat, info.lng) if info else None,
        era=info.era if info else None,
        source="wikidata-label",
        children=[],
    )
    return EtymologyResponse(word=lemma, root=node, node_count=1)


async def _add_candidate(
    primary_word: str,
    primary_lang: str,
    candidate: str,
    target_lang: str,
    source: str,
    cache: GraphCache,
    sem: asyncio.Semaphore,
) -> bool:
    """Fetch etymology for one translated word and add it to the concept group.

    Atlas mode: every translation is added regardless of shared ancestry, so the
    map shows the word's independent origin in each language (e.g. milk splits
    into Germanic *h₂melǵ-, Latin lac, and unrelated Semitic / Iranian roots)."""
    async with sem:
        try:
            existing = await cache.get(candidate, target_lang, source)
            if not existing:
                result = await get_etymology(
                    word=candidate, lang_code=target_lang, source=_SOURCES[source]
                )
                if result is None:
                    result = _single_node_response(candidate, target_lang)
                if result:
                    await cache.store(candidate, target_lang, source, result)
                    existing = result

            if existing:
                await cache.add_to_concept_group(
                    primary_word, primary_lang, source, candidate, target_lang
                )
                log.info("atlas entry: %s [%s] for %s", candidate, target_lang, primary_word)
                return True
        except Exception:
            log.warning("expansion failed: %s [%s]", candidate, target_lang, exc_info=True)
    return False


async def expand_word(
    word: str,
    lang: str,
    source: str,
    cache: GraphCache,
    translator: TranslationEngine,
    target_langs: list[str],
) -> None:
    """Background task: translate the word into every target language via the
    word's Wikidata concept labels, fetch each one's etymology, and store them
    all in the concept group. Candidate lookups run concurrently (bounded by
    _MAX_CONCURRENCY)."""
    await cache.init_concept_group(word, lang, source)

    eligible_langs = [l for l in target_langs if l != lang]
    candidates_by_lang: dict[str, list[str]] = await translator.translate_bulk(
        word, lang, eligible_langs
    )

    if not candidates_by_lang:
        log.info("no translations found for %s [%s] — skipping expansion", word, lang)
        await cache.finish_concept_group(word, lang, source)
        return

    sem = asyncio.Semaphore(_MAX_CONCURRENCY)
    tasks: list[asyncio.Task] = []

    for target_lang, candidates in candidates_by_lang.items():
        for candidate in candidates:
            if not candidate or candidate.lower() == word.lower():
                continue
            tasks.append(asyncio.create_task(
                _add_candidate(word, lang, candidate, target_lang, source, cache, sem)
            ))

    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)

    await cache.finish_concept_group(word, lang, source)
    log.info("expansion complete: %s [%s/%s] — %d languages", word, lang, source, len(tasks))
