"""Build the local Wiktextract index (Phase 3).

    uv run python -m app.scripts.ingest_wiktextract --input path/to/dump.jsonl.gz
    uv run python -m app.scripts.ingest_wiktextract          # download + build

The upstream raw combined dump is large (~2.6 GB gz / ~22 GB uncompressed,
refreshed regularly). We stream-filter it by language during ingest, so the
on-disk INDEX stays small (tens of MB for the configured languages) even though
the source download is large. The index is a read-only sidecar — keep it out of
git (see backend/.gitignore: data/*.sqlite).

Ancestry-aware filtering (roadmap Phase 3): filtering by `wiktextract_langs`
alone truncates chains that pass *through* proto/historical codes (ملح would
never reach Proto-Semitic). So pass 1 imports `wiktextract_langs ∪
required_ancestor_langs` and records every ancestor key its templates reference;
later passes re-stream the same local file to import those referenced ancestors
(bounded transitive depth). Two+ streaming reads of ONE local file — never a
second download, never a full DB import.

NOTE ON TEST COVERAGE: `iter_jsonl` and `build_index` are unit-tested against
small fixture slices (tests/test_wiktextract.py). The `download_dump` network
plumbing (resume / checksum / freshness) is NOT exercised by the test suite —
it needs real volume — and is kept deliberately small. "Index built from
fixtures" must not be read as "full-dump ingestion verified".
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
import urllib.request
from pathlib import Path
from typing import Iterator

from app.config import settings
from app.services.wiktextract_index import (
    INDEX_VERSION,
    IndexEntry,
    IndexWriter,
    normalize_lemma,
    template_refs,
)


# --- record streaming -------------------------------------------------------

def iter_jsonl(path: str | Path, max_bytes: int | None = None) -> Iterator[dict]:
    """Stream JSON objects from a .jsonl or .jsonl.gz file, decompressing on the fly.

    `max_bytes` caps decompressed bytes read (guardrail for partial ingests).
    Blank lines and malformed lines are skipped.
    """
    path = Path(path)
    opener = gzip.open if path.suffix == ".gz" else open
    read = 0
    with opener(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            read += len(line.encode("utf-8"))
            if max_bytes is not None and read > max_bytes:
                break
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def _record_key(rec: dict) -> tuple[str, str] | None:
    """Coarse (lang_code, normalized lemma) — the unit of ancestor following."""
    lc = rec.get("lang_code")
    word = rec.get("word")
    if not lc or not word:
        return None
    return lc, normalize_lemma(word)


def _fine_key(rec: dict) -> tuple[str, str, str, str] | None:
    """Fine (lang, lemma, etymology_number, pos) — the unit of de-duplication.

    A single (lang, lemma) can legitimately have several records: distinct
    etymologies (`etymology_number` 1, 2, …) and several parts of speech. The
    original index kept only the first, which could trace the WRONG etymology
    (the 'salt' class of bug). Keying on this finer tuple keeps them all; the
    source's `_pick_entry` chooses among them deterministically (sense
    disambiguation is Phase 4)."""
    ck = _record_key(rec)
    if ck is None:
        return None
    etynum = str(rec.get("etymology_number") or "")
    pos = rec.get("pos") or ""
    return ck[0], ck[1], etynum, pos


def _first(seq, *keys):
    for item in seq or []:
        for k in keys:
            v = item.get(k)
            if v:
                return v
    return None


def extract_entry(rec: dict) -> IndexEntry:
    """Map a Wiktextract record to the fields we index."""
    sounds = rec.get("sounds") or []
    senses = rec.get("senses") or []
    gloss = None
    for s in senses:
        glosses = s.get("glosses")
        if glosses:
            gloss = glosses[0]
            break
    return IndexEntry(
        lang_code=rec["lang_code"],
        word=rec["word"],
        etymology_number=str(rec.get("etymology_number") or ""),
        pos=rec.get("pos"),
        etymology_text=rec.get("etymology_text"),
        etymology_templates=rec.get("etymology_templates") or [],
        ipa=_first(sounds, "ipa"),
        transliteration=_first(sounds, "roman", "romanization"),
        gloss=gloss,
    )


# --- index build (the testable core) ----------------------------------------

def build_index(
    input_path: str | Path,
    db_path: str | Path,
    langs: list[str],
    required_ancestor_langs: list[str],
    max_bytes: int | None = None,
    max_passes: int = 5,
    dump_meta: dict[str, str] | None = None,
) -> dict[str, int]:
    """Two-pass ancestry-aware build. Re-streams the local file per pass.

    Returns simple counts for logging/meta.

    De-duplication is on the FINE key (lang, lemma, etymology_number, pos) so
    every distinct etymology/POS is kept, while ancestor following works on the
    COARSE key (lang, lemma) — the unit `template_refs` points at.
    """
    target_langs = set(langs) | set(required_ancestor_langs)
    imported_fine: set[tuple[str, str, str, str]] = set()
    imported_coarse: set[tuple[str, str]] = set()
    wanted: set[tuple[str, str]] = set()
    stats = {"pass1": 0, "ancestors": 0, "passes": 1}

    with IndexWriter(db_path) as w:
        # Pass 1 — source languages + required ancestor codes. Keep EVERY distinct
        # (etymology_number, pos) record so a multi-etymology word isn't truncated
        # to whichever record streamed first.
        for rec in iter_jsonl(input_path, max_bytes):
            ck = _record_key(rec)
            if ck is None or ck[0] not in target_langs:
                continue
            imported_coarse.add(ck)
            fk = _fine_key(rec)
            if fk not in imported_fine:
                w.add(extract_entry(rec))
                imported_fine.add(fk)
                stats["pass1"] += 1
            for ref in template_refs(rec.get("etymology_templates") or []):
                wanted.add(ref)

        # Transitive passes — pull in referenced ancestors of any language.
        p = 0
        while p < max_passes:
            to_find = wanted - imported_coarse
            if not to_find:
                break
            p += 1
            stats["passes"] = 1 + p
            found = 0
            for rec in iter_jsonl(input_path, max_bytes):
                ck = _record_key(rec)
                if ck is None or ck not in to_find:
                    continue
                fk = _fine_key(rec)
                if fk not in imported_fine:
                    w.add(extract_entry(rec))
                    imported_fine.add(fk)
                    found += 1
                    stats["ancestors"] += 1
                for ref in template_refs(rec.get("etymology_templates") or []):
                    wanted.add(ref)
            # A full stream means every available record for these coarse keys is
            # now imported — mark them done so a referenced-but-absent ancestor
            # isn't re-wanted on every subsequent pass.
            imported_coarse |= to_find
            if found == 0:
                break

        w.set_meta("index_version", str(INDEX_VERSION))
        w.set_meta("entry_count", str(len(imported_fine)))
        w.set_meta("source_count", str(stats["pass1"]))
        w.set_meta("ancestor_count", str(stats["ancestors"]))
        w.set_meta("coarse_count", str(len(imported_coarse)))
        w.set_meta("langs", ",".join(sorted(target_langs)))
        for k, v in (dump_meta or {}).items():
            w.set_meta(k, v)

    return stats


# --- download plumbing (NOT exercised by tests) -----------------------------

def download_dump(
    url: str, dest: str | Path, resume: bool = True, max_bytes: int | None = None
) -> str:
    """Stream a (possibly huge) dump to `dest`, supporting HTTP Range resume.

    Returns the SHA256 of the fully-downloaded file. Deliberately minimal — the
    test suite does not exercise this (it needs real volume); see module header.
    """
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    existing = dest.stat().st_size if (resume and dest.exists()) else 0

    req = urllib.request.Request(url, headers={"User-Agent": settings.wikimedia_user_agent})
    if existing:
        req.add_header("Range", f"bytes={existing}-")

    mode = "ab" if existing else "wb"
    with urllib.request.urlopen(req) as resp, open(dest, mode) as out:  # noqa: S310
        written = existing
        while True:
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
            written += len(chunk)
            if max_bytes is not None and written >= max_bytes:
                break

    h = hashlib.sha256()
    with open(dest, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build the local Wiktextract index.")
    ap.add_argument("--input", help="Local .jsonl(.gz) to ingest (skip download).")
    ap.add_argument("--url", default=settings.wiktextract_dump_url)
    ap.add_argument("--dump-path", default="data/raw-wiktextract-data.jsonl.gz")
    ap.add_argument("--out", default=settings.wiktextract_index_path)
    ap.add_argument("--languages", help="Comma-separated override of source languages.")
    ap.add_argument("--max-bytes", type=int, default=None)
    ap.add_argument("--no-resume", action="store_true")
    args = ap.parse_args(argv)

    langs = args.languages.split(",") if args.languages else settings.wiktextract_langs
    dump_meta: dict[str, str] = {}

    if args.input:
        input_path = args.input
    else:
        print(f"Downloading {args.url} → {args.dump_path} (resumable)…")
        sha = download_dump(args.url, args.dump_path, resume=not args.no_resume, max_bytes=args.max_bytes)
        dump_meta["dump_sha256"] = sha
        input_path = args.dump_path
        print(f"  sha256={sha}")

    print(f"Building index → {args.out}")
    stats = build_index(
        input_path=input_path,
        db_path=args.out,
        langs=langs,
        required_ancestor_langs=settings.wiktextract_required_ancestor_langs,
        max_bytes=args.max_bytes,
        dump_meta=dump_meta,
    )
    print(
        f"  done: {stats['pass1']} source entries + {stats['ancestors']} ancestors "
        f"in {stats['passes']} pass(es)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
