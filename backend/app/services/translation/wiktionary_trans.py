from __future__ import annotations

import logging
import re
import time

import httpx

from app.config import settings
from app.services.translation.base import TranslationEngine

log = logging.getLogger(__name__)

_BASE_URL = "https://en.wiktionary.org/w/api.php"
_cache: dict[str, tuple[float, str | None]] = {}

# Matches {{t|lang|word}}, {{t+|lang|word}}, {{tt|lang|word}}, {{tt+|lang|word}},
# {{t-check|lang|word}}, {{t+check|lang|word}}, etc.
_TRANS_RE = re.compile(r"\{\{t[t+\-check]*\|([a-z][a-z-]*)\|([^|{}\n\]<]+)")


async def _fetch_wikitext(word: str) -> str | None:
    """Fetch English Wiktionary wikitext for a word, with TTL cache."""
    key = f"wikt-trans:{word}"
    now = time.monotonic()
    if key in _cache:
        ts, text = _cache[key]
        if now - ts < settings.cache_ttl:
            return text
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                _BASE_URL,
                params={"action": "parse", "page": word, "prop": "wikitext", "format": "json"},
                headers={"User-Agent": settings.wikimedia_user_agent},
            )
            resp.raise_for_status()
            text = resp.json().get("parse", {}).get("wikitext", {}).get("*", "")
    except Exception:
        log.debug("Wiktionary translation fetch failed for %r", word, exc_info=True)
        text = ""
    _cache[key] = (now, text or None)
    return text or None


def _parse_translations(wikitext: str) -> dict[str, list[str]]:
    """Extract {lang_code: [word, ...]} from Wiktionary translation tables.
    First occurrence per language wins (primary / most-common sense)."""
    # Narrow to the English section so we don't pick up other languages' trans tables
    eng = re.search(r"==\s*English\s*==\n(.*?)(?=\n==\s*\w|\Z)", wikitext, re.S)
    section = eng.group(1) if eng else wikitext

    result: dict[str, list[str]] = {}
    for block in re.findall(r"\{\{trans-top.*?\{\{trans-bottom", section, re.S):
        for lang, raw_word in _TRANS_RE.findall(block):
            word = raw_word.strip().rstrip(",;").strip()
            if not word:
                continue
            if lang not in result:
                result[lang] = [word]
            elif word not in result[lang]:
                result[lang].append(word)
    return result


class WiktionaryTranslationEngine(TranslationEngine):
    """Translations sourced from English Wiktionary translation tables.

    Unlike machine translation, these are sense-anchored: the word comes from
    the translation section of the exact sense (e.g. 'fruit') rather than a
    general MT model, eliminating false homonym matches like pesca=fishing.
    """

    async def translate(self, word: str, source_lang: str, target_lang: str) -> str | None:
        candidates = await self.translate_bulk(word, source_lang, [target_lang])
        words = candidates.get(target_lang, [])
        return words[0] if words else None

    async def translate_bulk(
        self, word: str, source_lang: str, target_langs: list[str]
    ) -> dict[str, list[str]]:
        wikitext = await _fetch_wikitext(word)
        if not wikitext:
            return {}
        all_translations = _parse_translations(wikitext)
        return {
            lang: all_translations[lang]
            for lang in target_langs
            if lang in all_translations
        }
