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

_LANG_VARIANTS: dict[str, tuple[str, ...]] = {
    # Wiktionary often lists Persian under regional / historical varieties.
    # Prefer modern Iranian Persian, then Dari, then Classical Persian fallback.
    "fa": ("fa", "fa-ira", "prs", "fa-cls"),
    # English Wiktionary's Chinese translation tables commonly use Mandarin.
    "zh": ("zh", "cmn"),
}

# Matches {{t|lang|word}}, {{t+|lang|word}}, {{tt|lang|word}}, {{tt+|lang|word}},
# {{t-check|lang|word}}, {{t+check|lang|word}}, etc.
_TRANS_RE = re.compile(r"\{\{t[t+\-check]*\|([a-z][a-z-]*)\|([^|{}\n\]<]+)")
_ARABIC_DIACRITIC_RE = re.compile(r"[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed]")


def _clean_translation_word(raw: str) -> str:
    word = raw.strip().rstrip(",;").strip()
    return _ARABIC_DIACRITIC_RE.sub("", word).strip()


async def _fetch_page_wikitext(page: str) -> str | None:
    """Fetch English Wiktionary wikitext for a page, with TTL cache."""
    key = f"wikt-trans:{page}"
    now = time.monotonic()
    if key in _cache:
        ts, text = _cache[key]
        if now - ts < settings.cache_ttl:
            return text
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                _BASE_URL,
                params={"action": "parse", "page": page, "prop": "wikitext", "format": "json"},
                headers={"User-Agent": settings.wikimedia_user_agent},
            )
            resp.raise_for_status()
            text = resp.json().get("parse", {}).get("wikitext", {}).get("*", "")
    except Exception:
        log.debug("Wiktionary translation fetch failed for %r", page, exc_info=True)
        text = ""
    _cache[key] = (now, text or None)
    return text or None


async def _fetch_wikitext(word: str) -> str | None:
    """Fetch translation-bearing wikitext for an English Wiktionary word."""
    main = await _fetch_page_wikitext(word)
    if not main:
        return None

    # Large entries move translation tables to a /translations subpage.
    # The main page keeps only {{see translation subpage|...}}, so read both.
    if "{{see translation subpage" in main:
        subpage = await _fetch_page_wikitext(f"{word}/translations")
        if subpage:
            return f"{subpage}\n{main}"

    return main


def _parse_translations(wikitext: str) -> dict[str, list[str]]:
    """Extract {lang_code: [word, ...]} from Wiktionary translation tables.
    First occurrence per language wins (primary / most-common sense)."""
    # Narrow to English sections so we don't pick up other languages' trans tables.
    # Some lookups append a /translations subpage, producing a second English section.
    sections = re.findall(r"==\s*English\s*==\n(.*?)(?=\n==\s*\w|\Z)", wikitext, re.S)
    if not sections:
        sections = [wikitext]

    result: dict[str, list[str]] = {}
    for section in sections:
        for block in re.findall(r"\{\{trans-top.*?\{\{trans-bottom", section, re.S):
            for lang, raw_word in _TRANS_RE.findall(block):
                word = _clean_translation_word(raw_word)
                if not word:
                    continue
                if lang not in result:
                    result[lang] = [word]
                elif word not in result[lang]:
                    result[lang].append(word)
    return result


def _target_codes(target_lang: str) -> tuple[str, ...]:
    return _LANG_VARIANTS.get(target_lang, (target_lang,))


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
        result: dict[str, list[str]] = {}
        for target_lang in target_langs:
            words: list[str] = []
            for code in _target_codes(target_lang):
                for word in all_translations.get(code, []):
                    if word not in words:
                        words.append(word)
            if words:
                result[target_lang] = words
        return result
