from __future__ import annotations

import logging

from app.services.etymology_service import get_etymology
from app.services.graph_cache import GraphCache
from app.services.sources.combined import CombinedSource
from app.services.sources.wikidata import WikidataSource
from app.services.sources.wiktionary import WiktionarySource
from app.services.translation.base import TranslationEngine

log = logging.getLogger(__name__)

_SOURCES = {
    "combined": CombinedSource(),
    "wikidata": WikidataSource(),
    "wiktionary": WiktionarySource(),
}


async def expand_word(
    word: str,
    lang: str,
    source: str,
    cache: GraphCache,
    translator: TranslationEngine,
    target_langs: list[str],
) -> None:
    """Background task: translate word into each target language, fetch etymology, store results."""
    src = _SOURCES.get(source)
    if not src:
        return

    await cache.init_concept_group(word, lang, source)

    for target_lang in target_langs:
        if target_lang == lang:
            continue
        try:
            translated = await translator.translate(word, lang, target_lang)
            if not translated or translated == word:
                continue

            # Check cache first; only fetch from source on miss
            existing = await cache.get(translated, target_lang, source)
            if not existing:
                result = await get_etymology(word=translated, lang_code=target_lang, source=src)
                if result:
                    await cache.store(translated, target_lang, source, result)
                    existing = result

            if existing:
                related = await cache.shares_ancestry(word, lang, translated, target_lang, source)
                if related:
                    await cache.add_to_concept_group(word, lang, source, translated, target_lang)
                    log.info("expanded %s → %s [%s]", word, translated, target_lang)
                else:
                    log.info("skipped %s → %s [%s]: no shared ancestry", word, translated, target_lang)
        except Exception:
            log.warning("expansion failed for %s [%s]", word, target_lang, exc_info=True)

    await cache.finish_concept_group(word, lang, source)
    log.info("expansion complete: %s [%s/%s]", word, lang, source)
