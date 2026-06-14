import logging
import re
import time

import httpx

from app.config import settings
from app.data.language_registry import LANGUAGE_REGISTRY
from app.models.etymology import RawEtymologyEdge, RawEtymologyResult

logger = logging.getLogger(__name__)

WIKTIONARY_API = "https://en.wiktionary.org/w/api.php"

# Derived from LANGUAGE_REGISTRY — single source of truth for QID assignments.
_LANG_QID: dict[str, str] = {
    code: entry.qid
    for code, entry in LANGUAGE_REGISTRY.items()
    if entry.qid
}

# BCP-47 lang code → Wiktionary page section header name
_LANG_SECTION: dict[str, str] = {
    "en": "English", "fr": "French", "de": "German", "es": "Spanish",
    "it": "Italian", "pt": "Portuguese", "nl": "Dutch", "ru": "Russian",
    "ar": "Arabic", "fa": "Persian", "tr": "Turkish", "he": "Hebrew",
    "hi": "Hindi", "sv": "Swedish", "pl": "Polish", "uk": "Ukrainian",
    "ca": "Catalan", "gl": "Galician", "ro": "Romanian", "bg": "Bulgarian",
    "cs": "Czech", "sk": "Slovak", "hr": "Croatian", "lt": "Lithuanian",
    "lv": "Latvian", "fi": "Finnish", "hu": "Hungarian", "da": "Danish",
    "no": "Norwegian", "nb": "Norwegian Bokmål", "el": "Greek", "bn": "Bengali",
    # African
    "sw": "Swahili", "ha": "Hausa", "am": "Amharic", "yo": "Yoruba", "zu": "Zulu",
    # East Asian
    "zh": "Chinese", "ko": "Korean", "ja": "Japanese",
}

# Matches {{inh|…}}, {{der|…}}, {{bor|…}} and their + variants ({{inh+|…}} etc.)
# The + form is used in modern Wiktionary entries; semantically identical for our purposes.
# Group 1 = relation template, Group 2 = source lang code,
# Group 3 = source lemma (raw, may contain wiki markup).
_ETY_RE = re.compile(
    r"\{\{(inh|der|bor)\+?\|[^|{}]+\|([^|{}\s]+)\|([^|{}\n]+?)(?:\|[^{}]*)?\}\}"
)

_HEADER_RE = re.compile(r"(?m)^={2,6}\s*[^=\n].*?\s*={2,6}\s*$")
_ETY_HEADER_RE = re.compile(r"(?m)^(={2,6})\s*(Etymology(?:\s+\d+)?)\s*\1\s*$")
_WIKILINK_RE = re.compile(r"\[\[(?:[^|\]]+\|)?([^\]]+)\]\]")

_RELATION_MAP = {
    "inh": "inherited",
    "der": "derived",
    "bor": "borrowed",
}

_cache: dict[str, tuple[float, str | None]] = {}


def _clean_lemma(raw: str) -> str:
    lemma = _WIKILINK_RE.sub(r"\1", raw)  # [[word|display]] → display
    lemma = lemma.lstrip("*").strip()
    lemma = lemma.strip("[]")
    lemma = lemma.split("|", 1)[-1]
    lemma = lemma.strip(" ,.;:")
    return lemma or raw.lstrip("*").strip()


def _source_entry_id(page_word: str, lang_code: str, heading: str) -> str:
    heading_key = re.sub(r"\s+", "_", heading.strip())
    return f"wiktionary:{lang_code}:{page_word}#{heading_key}"


def _node_id(source_entry_id: str, node_lang: str, node_lemma: str) -> str:
    return f"{source_entry_id}:{node_lang}:{node_lemma}"


def _iter_etymology_sections(section: str) -> list[tuple[str, str]]:
    etymologies: list[tuple[str, str]] = []
    for match in _ETY_HEADER_RE.finditer(section):
        next_header = _HEADER_RE.search(section, match.end())
        end = next_header.start() if next_header else len(section)
        etymologies.append((match.group(2), section[match.end():end]))
    return etymologies


async def _fetch_wikitext(word: str) -> str | None:
    cache_key = f"wiktionary:{word}"
    now = time.monotonic()
    if cache_key in _cache:
        ts, result = _cache[cache_key]
        if now - ts < settings.cache_ttl:
            return result

    async with httpx.AsyncClient(timeout=settings.sparql_timeout) as client:
        try:
            resp = await client.get(
                WIKTIONARY_API,
                params={"action": "parse", "page": word, "prop": "wikitext", "format": "json"},
                headers={"User-Agent": settings.wikimedia_user_agent},
            )
        except httpx.TimeoutException:
            logger.warning("Wiktionary request timed out for '%s'", word)
            return None

    if not resp.is_success:
        logger.warning("Wiktionary returned %s for '%s'", resp.status_code, word)
        return None

    wikitext: str = resp.json().get("parse", {}).get("wikitext", {}).get("*", "")
    _cache[cache_key] = (now, wikitext or None)
    return wikitext or None


def _parse_chain(word: str, lang_code: str, wikitext: str) -> list[RawEtymologyEdge]:
    # Select the section matching the requested language.
    # Wiktionary pages list all languages alphabetically; without this we'd read
    # whichever language section happens to come first (e.g. Catalan before Italian).
    lang_name = _LANG_SECTION.get(lang_code, "English")
    lang_match = re.search(
        rf"==\s*{re.escape(lang_name)}\s*==\n(.*?)(?=\n==\s*\w|\Z)",
        wikitext, re.DOTALL,
    )
    if not lang_match:
        # If Wiktionary has language sections but not the requested one, this
        # word is not attested for the requested language. Do not parse another
        # language's etymology and label it as lang_code.
        if re.search(r"^==\s*[^=\n]+?\s*==\s*$", wikitext, re.MULTILINE):
            return []
        section = wikitext
    else:
        section = lang_match.group(1)

    etymologies = _iter_etymology_sections(section)
    if not etymologies:
        return []

    edges: list[RawEtymologyEdge] = []
    for heading, ety_text in etymologies:
        matches = _ETY_RE.findall(ety_text)  # [(relation, src_lang, raw_lemma), ...]
        if not matches:
            continue

        source_entry_id = _source_entry_id(word, lang_code, heading)

        # Build linear chain: searched word -> ancestor 0 -> ancestor 1 -> root
        chain: list[tuple[str, str]] = [(lang_code, word)] + [
            (lang, _clean_lemma(raw)) for _, lang, raw in matches
        ]

        # Emit EVERY node and link each to its IMMEDIATE successor in the chain.
        #
        # We deliberately do NOT skip nodes whose lang code has no QID, and we do
        # NOT walk forward to the next known-QID node. The old forward-walk
        # fabricated ancestry: for A→B(unknown)→C it dropped B and linked A→C,
        # inventing an edge that the source never stated. Now an unknown-code node
        # is kept (lang_qid=None, no coordinates) and the real adjacency A→B→C is
        # preserved (roadmap Phase 3: "keep the node, don't bridge and don't drop").
        #
        # `matches[i]` describes the edge from chain[i] to chain[i+1], so the
        # relation index lines up with the immediate-successor link.
        for i, (node_lang, node_lemma) in enumerate(chain):
            lang_qid = _LANG_QID.get(node_lang)  # may be None for unknown codes
            parent_id: str | None = None
            if i + 1 < len(chain):
                p_lang, p_lemma = chain[i + 1]
                parent_id = _node_id(source_entry_id, p_lang, p_lemma)
            relation = (
                _RELATION_MAP.get(matches[i][0], "inherited")
                if parent_id is not None and i < len(matches)
                else "inherited"
            )
            edges.append(RawEtymologyEdge(
                node_id=_node_id(source_entry_id, node_lang, node_lemma),
                lemma=node_lemma,
                lang_qid=lang_qid,
                lang_code=node_lang,
                relation=relation,
                source_entry_id=source_entry_id,
                parent_id=parent_id,
                source="wiktionary",
            ))

    return edges


class WiktionarySource:
    async def fetch_edges(
        self, word: str, lang_code: str, sense: str | None = None
    ) -> RawEtymologyResult:
        # `sense` is a Wiktextract-only selector (Phase 4); Wiktionary ignores it.
        wikitext = await _fetch_wikitext(word)
        if not wikitext:
            return RawEtymologyResult(edges=[])
        edges = _parse_chain(word, lang_code, wikitext)
        logger.info("Wiktionary: %d nodes for '%s'", len(edges), word)
        return RawEtymologyResult(edges=edges)
