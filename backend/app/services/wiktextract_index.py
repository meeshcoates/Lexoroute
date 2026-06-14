"""Local Wiktextract index — storage layer + shared parsing primitives.

Phase 3. The index is a read-only on-disk sidecar (SQLite, stdlib — no extra
dependency, guaranteed on Python 3.14; the access pattern is pure keyed lookup,
so DuckDB's columnar strengths don't apply). It is built once by
`app.scripts.ingest_wiktextract` and read by the Wiktextract source.

This module deliberately holds ONLY:
  - the lemma normalizer + lookup key (must be identical on the write and read
    sides, or pass-2 ancestor lookups silently miss),
  - the etymology-template name → relation maps (shared by ingest's ancestor
    collection and the source's edge/event extraction),
  - the SQLite read (`WiktextractIndex`) and write (`IndexWriter`) helpers.

The richer record → RawEtymologyResult parsing lives in
`app.services.sources.wiktextract` (it depends on app models); this module stays
model-free so the ingest script can import it without pulling the source stack.
"""
from __future__ import annotations

import json
import sqlite3
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

# Schema version of the on-disk index. Bump when the table layout changes so a
# stale index is detected rather than misread.
INDEX_VERSION = 1

# --- Etymology template vocabulary (shared write/read) ----------------------
# Ancestry templates produce a binary parent edge: entry → (arg2 lang, arg3 lemma).
# The `+` variants ({{inh+}} etc.) render "Inherited from …" but are otherwise
# identical, so they map to the same relation.
ANCESTRY_TEMPLATES: dict[str, str] = {
    "inh": "inherited", "inh+": "inherited",
    "der": "derived", "der+": "derived",
    "bor": "borrowed", "bor+": "borrowed",
    "lbor": "borrowed", "obor": "borrowed", "slbor": "borrowed",
    "cal": "calque", "cal+": "calque", "calque": "calque", "clq": "calque",
}

# Event templates produce an n-ary derivation: arg1 = result language, args 2..N
# = components (in arg1's language).
EVENT_TEMPLATES: dict[str, str] = {
    "compound": "compound", "com": "compound", "univerbation": "compound",
    "affix": "affix", "af": "affix",
    "prefix": "affix", "pre": "affix",
    "suffix": "affix", "suf": "affix",
    "blend": "blend", "blend of": "blend",
}


def normalize_lemma(lemma: str) -> str:
    """Normalize a lemma into its lookup form.

    Conservative (roadmap Principle 1): NFC + whitespace trim, strip the leading
    reconstruction `*`. NO case folding, NO diacritic folding — distinct lexemes
    must never merge. The SAME function keys the index and resolves template
    targets, so reconstructed forms (`*saltą` → `saltą`) line up.
    """
    s = unicodedata.normalize("NFC", lemma).strip()
    s = s.lstrip("*").strip()
    return s


def lookup_key(lang_code: str, lemma: str) -> tuple[str, str]:
    return lang_code, normalize_lemma(lemma)


def _arg(args: dict, key: str) -> str | None:
    v = args.get(key)
    if v is None:
        return None
    v = str(v).strip()
    return v or None


def template_refs(etymology_templates: list[dict]) -> list[tuple[str, str]]:
    """Referenced (lang_code, lemma) pairs from a record's etymology templates.

    Used by the ingest pass-2 ancestor collection: every code/lemma a chain or
    compound points at, so the referenced ancestor records get imported even when
    their language isn't in `wiktextract_langs`.
    """
    refs: list[tuple[str, str]] = []
    for tmpl in etymology_templates or []:
        name = (tmpl.get("name") or "").strip()
        args = tmpl.get("args") or {}
        if name in ANCESTRY_TEMPLATES:
            src_lang = _arg(args, "2")
            src_lemma = _arg(args, "3")
            if src_lang and src_lemma:
                refs.append((src_lang, normalize_lemma(src_lemma)))
        elif name in EVENT_TEMPLATES:
            lang = _arg(args, "1")
            if lang:
                i = 2
                while True:
                    comp = _arg(args, str(i))
                    if comp is None:
                        break
                    refs.append((lang, normalize_lemma(comp)))
                    i += 1
    return refs


@dataclass
class IndexEntry:
    lang_code: str
    word: str                       # original display form (case/diacritics kept)
    etymology_number: str           # "" when the word has a single etymology
    pos: str | None
    etymology_text: str | None
    etymology_templates: list[dict] = field(default_factory=list)
    ipa: str | None = None
    transliteration: str | None = None
    gloss: str | None = None


_CREATE_SQL = """
CREATE TABLE IF NOT EXISTS entries (
    lang_code            TEXT NOT NULL,
    lemma_key            TEXT NOT NULL,
    word                 TEXT NOT NULL,
    etymology_number     TEXT NOT NULL DEFAULT '',
    pos                  TEXT,
    etymology_text       TEXT,
    etymology_templates  TEXT,
    ipa                  TEXT,
    transliteration      TEXT,
    gloss                TEXT
);
CREATE INDEX IF NOT EXISTS idx_entries_lookup ON entries(lang_code, lemma_key);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


class IndexWriter:
    """Write side, used by the ingest script."""

    def __init__(self, db_path: str | Path) -> None:
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path))
        self._conn.executescript(_CREATE_SQL)
        # Faster bulk insert; this is a throwaway sidecar, not a system of record.
        self._conn.execute("PRAGMA journal_mode = OFF")
        self._conn.execute("PRAGMA synchronous = OFF")

    def add(self, entry: IndexEntry) -> None:
        self._conn.execute(
            """
            INSERT INTO entries (lang_code, lemma_key, word, etymology_number, pos,
                                 etymology_text, etymology_templates, ipa,
                                 transliteration, gloss)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entry.lang_code,
                normalize_lemma(entry.word),
                entry.word,
                entry.etymology_number or "",
                entry.pos,
                entry.etymology_text,
                json.dumps(entry.etymology_templates, ensure_ascii=False),
                entry.ipa,
                entry.transliteration,
                entry.gloss,
            ),
        )

    def set_meta(self, key: str, value: str) -> None:
        self._conn.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )

    def commit(self) -> None:
        self._conn.commit()

    def close(self) -> None:
        self._conn.commit()
        self._conn.close()

    def __enter__(self) -> "IndexWriter":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


class WiktextractIndex:
    """Read side, used by the Wiktextract source. Read-only; never mutates."""

    def __init__(self, db_path: str | Path) -> None:
        self.path = Path(db_path)

    def exists(self) -> bool:
        return self.path.is_file()

    def _connect(self) -> sqlite3.Connection:
        # Read-only URI so a misconfigured source can never write to the index.
        conn = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        return conn

    def get(self, lang_code: str, lemma: str) -> list[IndexEntry]:
        if not self.exists():
            return []
        _, key = lookup_key(lang_code, lemma)
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT * FROM entries WHERE lang_code = ? AND lemma_key = ?",
                (lang_code, key),
            ).fetchall()
        finally:
            conn.close()
        return [
            IndexEntry(
                lang_code=r["lang_code"],
                word=r["word"],
                etymology_number=r["etymology_number"] or "",
                pos=r["pos"],
                etymology_text=r["etymology_text"],
                etymology_templates=json.loads(r["etymology_templates"] or "[]"),
                ipa=r["ipa"],
                transliteration=r["transliteration"],
                gloss=r["gloss"],
            )
            for r in rows
        ]

    def meta(self) -> dict[str, str]:
        if not self.exists():
            return {}
        conn = self._connect()
        try:
            rows = conn.execute("SELECT key, value FROM meta").fetchall()
        finally:
            conn.close()
        return {r["key"]: r["value"] for r in rows}

    def version(self) -> int | None:
        """On-disk index_version, or None if absent/unparseable.

        The source compares this against INDEX_VERSION so a stale-layout index is
        rejected (degrade to empty) rather than silently misread."""
        raw = self.meta().get("index_version")
        try:
            return int(raw) if raw is not None else None
        except (TypeError, ValueError):
            return None
