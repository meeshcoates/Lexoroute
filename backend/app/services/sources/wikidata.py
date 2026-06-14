import logging
import re

from app.data.language_registry import QID_TO_LANG
from app.models.etymology import RawEtymologyEdge, RawEtymologyResult
from app.services import sparql as sparql_client

# BCP-47-ish: 2-8 alpha primary tag, optional alphanumeric subtags (gem-pro, ine-pro, ar-cls…)
_BCP47_RE = re.compile(r"^[a-zA-Z]{2,8}(-[a-zA-Z0-9]{1,8})*$")


def _validate_lang_code(lang_code: str) -> str:
    """Reject lang codes that would inject into a SPARQL language tag (@<code>)."""
    if not _BCP47_RE.match(lang_code):
        raise ValueError(f"Invalid BCP-47 language code: {lang_code!r}")
    return lang_code


def _sparql_literal(s: str) -> str:
    """Escape s for safe use inside a SPARQL double-quoted string literal.

    Python's str.format() does NOT re-scan substituted values, so curly braces
    in the value are inserted verbatim — no brace-doubling is needed or correct.
    Only the four characters that are special inside a SPARQL string need escaping.
    """
    return (
        s.replace("\\", "\\\\")
         .replace('"', '\\"')
         .replace("\n", "\\n")
         .replace("\r", "\\r")
    )

logger = logging.getLogger(__name__)

_LANG_QIDS = {
    "en": "Q1860",
    "fr": "Q150",
    "de": "Q188",
    "es": "Q1321",
    "it": "Q652",
    "pt": "Q5146",
    "nl": "Q7411",
    "ru": "Q7918",
    "ar": "Q13955",
    "fa": "Q9129",
    "tr": "Q256",
    "hi": "Q11059",
    "he": "Q9288",
    "bn": "Q9610",
    "sv": "Q9027",
    "pl": "Q809",
    "uk": "Q8798",
    "ca": "Q7026",
    "gl": "Q9307",
    "ro": "Q7913",
    "da": "Q9035",
    "nb": "Q9043",
    "cs": "Q9056",
    "fi": "Q1412",
    "hu": "Q9067",
    "el": "Q36510",
    "sw": "Q7838",
    "ha": "Q56475",
    "am": "Q28244",
    "yo": "Q34311",
    "zu": "Q10179",
    "zh": "Q7850",
    "ko": "Q9176",
    "ja": "Q5287",
}

# Find the Wikidata lexeme ID for a given word + language.
# Lexemes with a P5191 (derived-from) link are sorted first so we prefer
# entries that actually have etymology data.
_FIND_LEXEME_QUERY = """\
PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX wikibase: <http://wikiba.se/ontology#>
PREFIX dct: <http://purl.org/dc/terms/>

SELECT ?lex (BOUND(?parent) AS ?hasEtymology) WHERE {{
  ?lex wikibase:lemma "{word}"@{lang_code} .
  ?lex dct:language wd:{lang_qid} .
  OPTIONAL {{ ?lex wdt:P5191 ?parent }}
}}
ORDER BY DESC(?hasEtymology)
LIMIT 1
"""

# Get a single lexeme's lemma, language, and optional direct parent
_NODE_INFO_QUERY = """\
PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX wikibase: <http://wikiba.se/ontology#>
PREFIX dct: <http://purl.org/dc/terms/>

SELECT ?nodeLemma ?lang ?parent WHERE {{
  wd:{node_id} wikibase:lemma ?nodeLemma .
  wd:{node_id} dct:language ?lang .
  OPTIONAL {{ wd:{node_id} wdt:P5191 ?parent }}
}}
LIMIT 1
"""

# Get all direct children of a given lexeme (one hop only)
_CHILDREN_QUERY = """\
PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX wikibase: <http://wikiba.se/ontology#>
PREFIX dct: <http://purl.org/dc/terms/>

SELECT DISTINCT ?node ?nodeLemma ?lang WHERE {{
  ?node wdt:P5191 wd:{parent_id} .
  ?node wikibase:lemma ?nodeLemma .
  ?node dct:language ?lang .
}}
LIMIT 50
"""


class WikidataSource:
    async def fetch_edges(
        self, word: str, lang_code: str, sense: str | None = None
    ) -> RawEtymologyResult:
        # `sense` is a Wiktextract-only selector (Phase 4); Wikidata ignores it.
        try:
            _validate_lang_code(lang_code)
        except ValueError:
            logger.warning("fetch_edges: invalid lang_code %r — skipping", lang_code)
            return RawEtymologyResult(edges=[])

        lang_qid = _LANG_QIDS.get(lang_code)
        if not lang_qid:
            logger.info("Unsupported Wikidata lexeme language: %s", lang_code)
            return RawEtymologyResult(edges=[])

        # Step 1: find the starting lexeme ID
        lex_rows = await sparql_client.query(
            _FIND_LEXEME_QUERY.format(
                word=_sparql_literal(word),
                lang_code=lang_code,
                lang_qid=lang_qid,
            ),
            cache_key=f"wikidata:lex:{word}:{lang_code}",
        )
        if not lex_rows:
            logger.info("No lexeme found for '%s'@%s", word, lang_code)
            return RawEtymologyResult(edges=[])
        start_id = sparql_client._qid(sparql_client._val(lex_rows[0], "lex"))
        if not start_id:
            return RawEtymologyResult(edges=[])
        logger.info("Found lexeme %s for '%s'@%s", start_id, word, lang_code)

        # Step 2: walk UP the ancestor chain (max 10 hops)
        edges: list[RawEtymologyEdge] = []
        visited: set[str] = set()
        current_id: str | None = start_id

        while current_id and current_id not in visited and len(visited) < 10:
            visited.add(current_id)
            rows = await sparql_client.query(
                _NODE_INFO_QUERY.format(node_id=current_id),
                cache_key=f"wikidata:node:{current_id}",
            )
            if not rows:
                break
            row = rows[0]
            lemma = sparql_client._val(row, "nodeLemma") or ""
            lang_qid_val = sparql_client._qid(sparql_client._val(row, "lang"))
            parent_uri = sparql_client._val(row, "parent")
            parent_id = sparql_client._qid(parent_uri) if parent_uri else None

            if lang_qid_val is None:
                break

            logger.info("Node %s: lemma=%r lang=%s parent=%s", current_id, lemma, lang_qid_val, parent_id)
            edges.append(RawEtymologyEdge(
                node_id=current_id,
                lemma=lemma,
                lang_qid=lang_qid_val,
                lang_code=QID_TO_LANG.get(lang_qid_val),
                source_entry_id=current_id,
                parent_id=parent_id,
                source="wikidata",
            ))
            current_id = parent_id

        # Step 3: from root, fetch direct children (one level only)
        root_id = next((e.node_id for e in edges if e.parent_id is None), None)
        if root_id:
            child_rows = await sparql_client.query(
                _CHILDREN_QUERY.format(parent_id=root_id),
                cache_key=f"wikidata:children:{root_id}",
            )
            for row in child_rows:
                node_id = sparql_client._qid(sparql_client._val(row, "node"))
                lang_qid_val = sparql_client._qid(sparql_client._val(row, "lang"))
                lemma = sparql_client._val(row, "nodeLemma") or ""
                if node_id and lang_qid_val and node_id not in visited:
                    edges.append(RawEtymologyEdge(
                        node_id=node_id,
                        lemma=lemma,
                        lang_qid=lang_qid_val,
                        lang_code=QID_TO_LANG.get(lang_qid_val),
                        source_entry_id=node_id,
                        parent_id=root_id,
                        source="wikidata",
                    ))
                    visited.add(node_id)

        return RawEtymologyResult(edges=edges)
