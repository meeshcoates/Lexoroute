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


def _pick_concept(hits: list[dict], word: str, source_lang: str) -> str | None:
    """Choose the concept item from search hits — or None if none is trustworthy.

    wbsearchentities fuzzy-matches labels and aliases across *all* languages, so
    the top hit is frequently a decoy. Two failure modes we must reject:

    - Proper-noun decoys (e.g. 'meat' → 'County Meath', 'milk' → the film).
    - Cross-language fuzzy aliases (e.g. the Persian 'یار' searched as English
      prefix-matches the Central Kurdish alias of 'association football', filling
      the whole atlas with football). These betray themselves via the `match`
      block: `match.language` is some other language, not the one we searched.

    So we only trust a hit that matched **in the search language** with the exact
    query text (label first, then alias to keep synonyms like soccer→football),
    plus a plain exact-label fallback. If nothing qualifies we return None and the
    caller skips expansion — far better than a confidently wrong concept."""
    wl = word.casefold()

    def src_match(h: dict, match_type: str, *, fold: bool) -> bool:
        m = h.get("match", {})
        if m.get("type") != match_type or m.get("language") != source_lang:
            return False
        text = m.get("text") or ""
        return text.casefold() == wl if fold else text == word

    def label_eq(h: dict, *, fold: bool) -> bool:
        label = h.get("label") or ""
        return label.casefold() == wl if fold else label == word

    # Tier 1 — case-sensitive exact match in the search language. The router
    # lowercases the query, and Wikidata labels common-noun concepts in lowercase
    # but proper nouns in Title Case, so this prefers 'peach' (fruit) over the
    # 'Peach' surname/colour/character hits that rank above it.
    for h in hits:
        if src_match(h, "label", fold=False) or label_eq(h, fold=False):
            return h["id"]
    # Tier 2 — case-insensitive exact label match in the search language.
    for h in hits:
        if src_match(h, "label", fold=True) or label_eq(h, fold=True):
            return h["id"]
    # Tier 3 — exact alias match in the search language, keeping synonyms (soccer→football).
    for h in hits:
        if src_match(h, "alias", fold=True):
            return h["id"]
    # Tier 4 — nothing matched in the search language; refuse rather than return a
    # fuzzy cross-language decoy (e.g. 'یار' prefix-matching a Kurdish football alias).
    return None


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
            qid = _pick_concept(hits, word, source_lang)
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
