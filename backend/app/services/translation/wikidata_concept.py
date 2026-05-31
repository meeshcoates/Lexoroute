from __future__ import annotations

import logging
import time

import httpx

from app.config import settings
from app.services.translation.base import TranslationEngine

log = logging.getLogger(__name__)

_WIKIDATA_API = "https://www.wikidata.org/w/api.php"

# word|source_lang -> (timestamp, {lang_code: label})
_cache: dict[str, tuple[float, dict[str, str]]] = {}


def _pick_concept(hits: list[dict], word: str) -> str | None:
    """Choose the concept item from search hits.

    wbsearchentities fuzzy-matches aliases, so the top hit for a common noun is
    often a proper-noun decoy (e.g. 'meat' → 'County Meath', 'milk' → the film).
    Wikidata labels common-noun concepts in lowercase and proper nouns in title
    case, so a case-sensitive exact label match on the (lowercased) query reliably
    selects the concept over surnames, films, bands, and place names."""
    # 1. exact label match, case-sensitive — prefers lowercase common-noun concepts
    for h in hits:
        if h.get("label") == word:
            return h["id"]
    # 2. exact label match, case-insensitive
    wl = word.lower()
    for h in hits:
        if h.get("label", "").lower() == wl:
            return h["id"]
    # 3. fall back to the top hit
    return hits[0]["id"] if hits else None


async def _resolve_labels(word: str, source_lang: str) -> dict[str, str]:
    """Resolve a word to its Wikidata concept item, then return that item's
    labels in every available language: {lang_code: label}.

    This is sense-anchored translation — the concept item (e.g. Q8495 'milk,
    the white liquid') carries the correct noun in ~300 languages, which is what
    the family atlas needs (every language's word, not just genetic cognates)."""
    key = f"{word}|{source_lang}"
    now = time.monotonic()
    if key in _cache:
        ts, labels = _cache[key]
        if now - ts < settings.cache_ttl:
            return labels

    labels: dict[str, str] = {}
    headers = {"User-Agent": settings.wikimedia_user_agent}
    try:
        async with httpx.AsyncClient(timeout=15.0, headers=headers) as client:
            search = await client.get(_WIKIDATA_API, params={
                "action": "wbsearchentities", "search": word, "language": source_lang,
                "type": "item", "limit": 10, "format": "json",
            })
            hits = search.json().get("search", [])
            qid = _pick_concept(hits, word)
            if qid:
                ent = await client.get(_WIKIDATA_API, params={
                    "action": "wbgetentities", "ids": qid, "props": "labels", "format": "json",
                })
                raw = ent.json().get("entities", {}).get(qid, {}).get("labels", {})
                labels = {code: v["value"] for code, v in raw.items() if v.get("value")}
    except Exception:
        log.debug("Wikidata concept resolution failed for %r [%s]", word, source_lang, exc_info=True)

    _cache[key] = (now, labels)
    return labels


class WikidataConceptTranslator(TranslationEngine):
    """Translations sourced from a Wikidata concept item's multilingual labels.

    Resolves the word to its concept (via wbsearchentities) and reads that item's
    labels across all languages. Unlike machine translation or Wiktionary tables,
    this covers ~300 languages with the exact, sense-correct noun, making it the
    right source for a 'word for X in every language' atlas."""

    async def translate(self, word: str, source_lang: str, target_lang: str) -> str | None:
        labels = await _resolve_labels(word, source_lang)
        return labels.get(target_lang)

    async def translate_bulk(
        self, word: str, source_lang: str, target_langs: list[str]
    ) -> dict[str, list[str]]:
        labels = await _resolve_labels(word, source_lang)
        return {
            lang: [labels[lang]]
            for lang in target_langs
            if lang in labels
        }
