import logging
import re
import time

import httpx

from app.config import settings
from app.models.etymology import RawEtymologyEdge

logger = logging.getLogger(__name__)

WIKTIONARY_API = "https://en.wiktionary.org/w/api.php"

# Wiktionary language codes → Wikidata QIDs (must match language_coords.py)
_LANG_QID: dict[str, str] = {
    # Modern languages
    "en":       "Q1860",
    "fr":       "Q150",
    "de":       "Q188",
    "es":       "Q1321",
    "it":       "Q652",
    "pt":       "Q5146",
    "nl":       "Q7411",    # Dutch (Q1412 is actually Finnish — see below)
    "ru":       "Q7918",
    "ar":       "Q13955",
    "fa":       "Q9129",
    "tr":       "Q256",
    "hi":       "Q11059",
    "he":       "Q9288",
    "sa":       "Q58680",
    "bn":       "Q9610",
    "sv":       "Q9027",    # Swedish
    "pl":       "Q809",     # Polish
    "uk":       "Q8798",    # Ukrainian
    "ca":       "Q7026",    # Catalan
    "gl":       "Q9307",    # Galician
    "ro":       "Q7913",    # Romanian
    "da":       "Q9035",    # Danish
    "nb":       "Q9043",    # Norwegian (Bokmål; Wikidata labels concepts under 'nb')
    "cs":       "Q9056",    # Czech
    "fi":       "Q1412",    # Finnish
    "hu":       "Q9067",    # Hungarian
    "el":       "Q36510",   # Modern Greek
    "sw":       "Q7838",    # Swahili
    "ha":       "Q56475",   # Hausa
    "am":       "Q28244",   # Amharic
    "yo":       "Q34311",   # Yoruba
    "zu":       "Q10179",   # Zulu
    "zh":       "Q7850",    # Chinese
    "ko":       "Q9176",    # Korean
    "ja":       "Q5287",    # Japanese
    # Historical — English branch
    "enm":      "Q1568",    # Middle English
    "ang":      "Q42365",   # Old English
    # Historical — French / Gallo-Romance
    "fro":      "Q35222",   # Old French
    "frm":      "Q35226",   # Middle French
    "pro":      "Q35032",   # Old Occitan / Old Provençal
    # Historical — Germanic
    "gem-pro":  "Q35219",   # Proto-Germanic
    "gmw-pro":  "Q56388",   # Proto-West Germanic
    "gmh":      "Q188044",  # Middle High German
    "goh":      "Q35218",   # Old High German
    "osx":      "Q36652",   # Old Saxon
    "dum":      "Q20522",   # Middle Dutch
    "non":      "Q33918",   # Old Norse
    "got":      "Q35722",   # Gothic
    # Historical — Latin / Italic
    "la":       "Q397",
    "la-lat":   "Q397",     # Late Latin
    "la-vul":   "Q20107594",# Vulgar Latin
    "la-med":   "Q397",     # Medieval Latin
    "ML.":      "Q397",     # Medieval Latin abbreviation used in wikitext
    "la-cla":   "Q397",     # Classical Latin
    "itc-pro":  "Q35238",   # Proto-Italic
    # Historical — Greek
    "grc":      "Q35497",   # Ancient Greek
    "el":       "Q36510",   # Modern Greek
    # Historical — Iranian
    "peo":      "Q9168",    # Old Persian
    "pal":      "Q56452",   # Middle Persian
    "xbc":      "Q9129",    # Bactrian → Persian coords
    # Historical — Slavic
    "sla-pro":  "Q34228",   # Proto-Slavic
    "orv":      "Q7918",    # Old East Slavic → Russian coords
    "cu":       "Q35499",   # Old Church Slavonic
    # Historical — Indo-Iranian / Indo-European
    "ine-pro":  "Q37575",   # Proto-Indo-European
    "ira-pro":  "Q37575",   # Proto-Iranian → PIE coords
    "iir-pro":  "Q37575",   # Proto-Indo-Iranian → PIE coords
    # Historical — Semitic
    "ar-cls":   "Q13955",   # Classical Arabic → Arabic coords
    "syc":      "Q9168",    # Classical Syriac → Persian/Near East coords
    # Historical — other
    "ota":      "Q256",     # Ottoman Turkish → Turkish coords
    "xcl":      "Q9288",    # Classical Armenian → Hebrew/Near East coords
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
# Group 1 = source lang code, Group 2 = source lemma (raw, may contain wiki markup).
_ETY_RE = re.compile(
    r"\{\{(?:inh|der|bor)\+?\|[^|{}]+\|([^|{}\s]+)\|([^|{}\n]+?)(?:\|[^{}]*)?\}\}"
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
