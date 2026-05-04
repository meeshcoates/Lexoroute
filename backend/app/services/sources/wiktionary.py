import logging
import re
import time

import httpx

from app.config import settings
from app.models.etymology import RawEtymologyEdge

logger = logging.getLogger(__name__)

WIKTIONARY_API = "https://en.wiktionary.org/w/api.php"

# Wiktionary 3-letter language codes → Wikidata QIDs (must match language_coords.py)
_LANG_QID: dict[str, str] = {
    "en":      "Q1860",
    "enm":     "Q1568",    # Middle English
    "ang":     "Q42365",   # Old English
    "fro":     "Q35222",   # Old French
    "fr":      "Q150",
    "la":      "Q397",
    "la-lat":  "Q397",     # Late Latin
    "la-vul":  "Q20107594",# Vulgar Latin
    "ML.":     "Q397",     # Medieval Latin abbreviation used in wikitext
    "la-med":  "Q397",     # Medieval Latin
    "grc":     "Q35497",   # Ancient Greek
    "ar":      "Q13955",
    "fa":      "Q9129",    # Persian (Farsi)
    "pal":     "Q56452",   # Middle Persian
    "peo":     "Q9168",    # Old Persian
    "tr":      "Q256",
    "de":      "Q188",
    "es":      "Q1321",
    "pt":      "Q5146",
    "ru":      "Q7918",
    "orv":     "Q7918",    # Old East Slavic → Russian coords
    "hi":      "Q11059",
    "sa":      "Q58680",
    "he":      "Q9288",
    "nl":      "Q1412",
    "non":     "Q33918",   # Old Norse
    "gem-pro": "Q35219",   # Proto-Germanic
    "ine-pro": "Q37575",   # Proto-Indo-European
    "it":      "Q652",
    "bn":      "Q9610",
}

# Matches {{inh|…}}, {{der|…}}, {{bor|…}} — the three "ancestry" template types.
# Group 1 = source lang code, Group 2 = source lemma (raw, may contain wiki markup).
_ETY_RE = re.compile(
    r"\{\{(?:inh|der|bor)\|[^|{}]+\|([^|{}\s]+)\|([^|{}\n]+?)(?:\|[^{}]*)?\}\}"
)

_WIKILINK_RE = re.compile(r"\[\[(?:[^|\]]+\|)?([^\]]+)\]\]")

_cache: dict[str, tuple[float, str | None]] = {}


def _clean_lemma(raw: str) -> str:
    lemma = _WIKILINK_RE.sub(r"\1", raw)  # [[word|display]] → display
    lemma = lemma.lstrip("*").strip()
    lemma = lemma.strip("[]")
    lemma = lemma.split("|", 1)[-1]
    lemma = lemma.strip(" ,.;:")
    return lemma or raw.lstrip("*").strip()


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
    # Narrow to the English section first (pages are multi-lingual)
    eng_match = re.search(r"==\s*English\s*==\n(.*?)(?=\n==\s*\w|\Z)", wikitext, re.DOTALL)
    section = eng_match.group(1) if eng_match else wikitext

    # Find the first Etymology (sub)section
    ety_match = re.search(
        r"={2,4}\s*Etymology(?:\s*\d+)?\s*={2,4}\n(.*?)(?=\n={2,4}|\Z)",
        section, re.DOTALL,
    )
    if not ety_match:
        return []

    ety_text = ety_match.group(1)
    matches = _ETY_RE.findall(ety_text)  # [(src_lang, raw_lemma), ...]
    if not matches:
        return []

    # Build linear chain: searched word → ancestor 0 → ancestor 1 → … → root
    chain: list[tuple[str, str]] = [(lang_code, word)] + [
        (lang, _clean_lemma(raw)) for lang, raw in matches
    ]

    edges: list[RawEtymologyEdge] = []
    for i, (node_lang, node_lemma) in enumerate(chain):
        lang_qid = _LANG_QID.get(node_lang)
        if not lang_qid:
            continue
        parent_id: str | None = None
        # Walk forward to find the next node that has a known QID
        for j in range(i + 1, len(chain)):
            p_lang, p_lemma = chain[j]
            if _LANG_QID.get(p_lang):
                parent_id = f"wiktionary:{p_lang}:{p_lemma}"
                break
        edges.append(RawEtymologyEdge(
            node_id=f"wiktionary:{node_lang}:{node_lemma}",
            lemma=node_lemma,
            lang_qid=lang_qid,
            parent_id=parent_id,
            source="wiktionary",
        ))

    return edges


class WiktionarySource:
    async def fetch_edges(self, word: str, lang_code: str) -> list[RawEtymologyEdge]:
        wikitext = await _fetch_wikitext(word)
        if not wikitext:
            return []
        edges = _parse_chain(word, lang_code, wikitext)
        logger.info("Wiktionary: %d nodes for '%s'", len(edges), word)
        return edges
