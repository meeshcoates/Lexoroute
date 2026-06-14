"""Wiktextract source — reads the local kaikki index (Phase 3).

Returns a referentially-complete `RawEtymologyResult`:
  - typed binary parent edges (inherited/borrowed/derived/calque) built from
    `etymology_templates`,
  - n-ary `DerivationEvent`s for compound/affix/blend, ALSO emitted as pairwise
    `relation=compound|affix|blend` edges so the existing edge-based renderer
    shows components (the structured events feed the Phase-5 n-ary event UI),
  - IPA / transliteration / gloss captured per node.

Correctness rules (roadmap Phase 3):
  - unknown language codes are KEPT (lang_qid=None, no coords), never bridged
    across and never dropped — every node is referentially present in `nodes`,
  - reconstructed/template-only forms are legitimate, provenance-backed nodes
    (lower confidence), never fabricated-away,
  - a missing index degrades to an empty result with a diagnostic; it never
    hard-fails the request.

The chain is reconstructed from each record's templates in document order and
extended by recursively looking up the oldest ancestor's own record — so a chain
split across records (ملح → Classical Arabic → Proto-Semitic) is reassembled.
"""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from app.config import settings
from app.data.language_registry import LANGUAGE_REGISTRY
from app.models.etymology import (
    DerivationComponent,
    DerivationEvent,
    RawEtymologyEdge,
    RawEtymologyResult,
    RawNode,
    SenseCandidate,
)
from app.services.wiktextract_index import (
    ANCESTRY_TEMPLATES,
    EVENT_TEMPLATES,
    INDEX_VERSION,
    IndexEntry,
    WiktextractIndex,
    normalize_lemma,
)

logger = logging.getLogger(__name__)

# Derived from the registry — same single source of truth used by wiktionary.py.
_LANG_QID: dict[str, str] = {
    code: entry.qid for code, entry in LANGUAGE_REGISTRY.items() if entry.qid
}

# backend root = .../backend (this file: backend/app/services/sources/wiktextract.py)
_BACKEND_ROOT = Path(__file__).resolve().parents[3]


def _resolve_index_path(p: str) -> Path:
    path = Path(p)
    return path if path.is_absolute() else _BACKEND_ROOT / path


def _node_id(lang_code: str, lemma: str) -> str:
    """Stable per-(lang, normalized-lemma) id so the same etymon reached via
    different records coincides (edges dedupe, no duplicate nodes)."""
    return f"wiktextract:{lang_code}:{normalize_lemma(lemma)}"


def _arg(args: dict, key: str) -> str | None:
    v = args.get(key)
    if v is None:
        return None
    v = str(v).strip()
    return v or None


def _etymology_number(entry: IndexEntry) -> int:
    """Numeric etymology_number for deterministic ordering ('10' sorts after '2')."""
    try:
        return int(entry.etymology_number)
    except (TypeError, ValueError):
        return 0


def _group_sort_key(group: str) -> int:
    try:
        return int(group)
    except (TypeError, ValueError):
        return 0


def _pick_entry(entries: list[IndexEntry]) -> IndexEntry | None:
    """Pick the single etymology to trace, deterministically.

    The index keeps ALL etymologies/POS for a (lang, lemma) so nothing is
    dropped at ingest; the choice of WHICH to trace happens here. Multi-etymology
    disambiguation is Phase 4 (the sense picker) — until then we trace ONE
    coherent etymology rather than merging several into a noisy graph (roadmap
    1a). Preference: entries carrying templates, then the lowest etymology_number
    (numeric). `min` is stable, so equal keys keep index order.
    """
    if not entries:
        return None
    with_templates = [e for e in entries if e.etymology_templates]
    return min(with_templates or entries, key=_etymology_number)


class WiktextractSource:
    def __init__(self, index_path: str | None = None) -> None:
        self._index = WiktextractIndex(
            _resolve_index_path(index_path or settings.wiktextract_index_path)
        )

    async def fetch_edges(
        self, word: str, lang_code: str, sense: str | None = None
    ) -> RawEtymologyResult:
        if not self._index.exists():
            logger.info("Wiktextract index not found at %s; source disabled", self._index.path)
            return RawEtymologyResult(
                edges=[], diagnostics=[f"wiktextract index not found at {self._index.path}"]
            )
        # A stale-layout index must be rejected, not misread (roadmap: detect
        # rather than silently behave incorrectly).
        version = self._index.version()
        if version != INDEX_VERSION:
            logger.warning(
                "Wiktextract index at %s has version %s, expected %s; source disabled",
                self._index.path, version, INDEX_VERSION,
            )
            return RawEtymologyResult(
                edges=[],
                diagnostics=[
                    f"wiktextract index version mismatch at {self._index.path}: "
                    f"found {version}, expected {INDEX_VERSION}; rebuild with "
                    "`uv run python -m app.scripts.ingest_wiktextract`"
                ],
            )
        # SQLite access is sync; keep the event loop free.
        return await asyncio.to_thread(self._walk, word, lang_code, sense)

    async def list_senses(self, word: str, lang_code: str) -> list[SenseCandidate]:
        """Sense candidates for the Phase-4 picker, read from the index.

        Reuses the Phase-3 index (no extra fetch cost). Degrades to an empty list
        when the index is missing or stale — the frontend then traces silently
        (0–1 sense ⇒ no picker)."""
        if not self._index.exists() or self._index.version() != INDEX_VERSION:
            return []
        return await asyncio.to_thread(self._list_senses, word, lang_code)

    def _list_senses(self, word: str, lang_code: str) -> list[SenseCandidate]:
        out: list[SenseCandidate] = []
        for e in self._index.get(lang_code, word):
            group = e.etymology_number or "1"
            out.append(SenseCandidate(
                sense_id=f"{lang_code}:{normalize_lemma(word)}:ety{group}:{e.pos or 'x'}",
                pos=e.pos,
                gloss=e.gloss,
                etymology_group=group,
                ipa=e.ipa,
                transliteration=e.transliteration,
            ))
        out.sort(key=lambda s: (_group_sort_key(s.etymology_group), s.pos or ""))
        return out

    # -- internals (run in a worker thread) ---------------------------------

    def _walk(self, word: str, lang_code: str, sense: str | None = None) -> RawEtymologyResult:
        ctx = _WalkContext()
        self._process(lang_code, word, 0, ctx, target_group=sense)
        return RawEtymologyResult(
            nodes=list(ctx.nodes.values()),
            edges=ctx.edges,
            events=ctx.events,
            diagnostics=ctx.diagnostics,
        )

    def _ensure_node(
        self,
        ctx: "_WalkContext",
        lang_code: str,
        lemma: str,
        *,
        reconstructed: bool = False,
    ) -> str:
        nid = _node_id(lang_code, lemma)
        lemma_norm = normalize_lemma(lemma)
        if nid not in ctx.nodes:
            known = lang_code in LANGUAGE_REGISTRY
            if reconstructed:
                kind, confidence = "reconstructed", 0.7
            elif not known:
                kind, confidence = "unknown", 0.6
            else:
                kind, confidence = "normal", 1.0
            ctx.nodes[nid] = RawNode(
                node_id=nid,
                lemma=lemma_norm,
                lang_code=lang_code,
                lang_qid=_LANG_QID.get(lang_code),
                kind=kind,
                confidence=confidence,
            )
        return nid

    def _select_entry(self, entries: list[IndexEntry], target_group: str | None) -> IndexEntry | None:
        """Pick the entry for the requested etymology group (Phase-4 sense), or
        fall back to the deterministic default when none is requested/matches."""
        if target_group:
            for e in entries:
                if (e.etymology_number or "1") == target_group:
                    return e
        return _pick_entry(entries)

    def _process(
        self, lang_code: str, lemma: str, depth: int, ctx: "_WalkContext",
        target_group: str | None = None,
    ) -> str:
        nid = self._ensure_node(ctx, lang_code, lemma)
        key = (lang_code, normalize_lemma(lemma))
        if key in ctx.visited or depth > settings.wiktextract_max_depth:
            return nid
        ctx.visited.add(key)

        entries = self._index.get(lang_code, lemma)
        # target_group only steers the searched head; ancestors (recursion below)
        # trace their own single etymology.
        rec = self._select_entry(entries, target_group)
        if rec is None:
            return nid

        # Surface multi-etymology ambiguity (the sense picker resolves it in
        # Phase 4). We trace exactly one coherent etymology; record which.
        distinct = sorted({e.etymology_number or "1" for e in entries if e.etymology_templates})
        if len(distinct) > 1:
            ctx.diagnostics.append(
                f"multiple_etymologies: {lang_code}:{normalize_lemma(lemma)} has "
                f"{len(distinct)} etymologies {distinct}; traced "
                f"#{rec.etymology_number or '1'} (sense disambiguation is Phase 4)"
            )

        # Fill headword metadata from its own record.
        node = ctx.nodes[nid]
        if node.source_entry_id is None:
            node.source_entry_id = (
                f"wiktextract:{lang_code}:{normalize_lemma(lemma)}"
                f"#{rec.etymology_number or '1'}"
            )
        node.ipa = node.ipa or rec.ipa
        node.transliteration = node.transliteration or rec.transliteration
        node.gloss = node.gloss or rec.gloss

        # Separate templates into the ancestry chain and the derivation events.
        ancestry: list[tuple[str, str, str, str | None, str | None, bool]] = []
        for tmpl in rec.etymology_templates:
            name = (tmpl.get("name") or "").strip()
            args = tmpl.get("args") or {}
            if name in ANCESTRY_TEMPLATES:
                src_lang = _arg(args, "2")
                src_lemma = _arg(args, "3")
                if src_lang and src_lemma:
                    ancestry.append((
                        ANCESTRY_TEMPLATES[name],
                        src_lang,
                        src_lemma,
                        _arg(args, "tr"),
                        _arg(args, "t") or _arg(args, "4") or _arg(args, "5"),
                        src_lemma.lstrip().startswith("*"),
                    ))
            elif name in EVENT_TEMPLATES:
                self._add_event(name, args, nid, lang_code, normalize_lemma(lemma), ctx)

        # Build the ancestry chain: headword -> a0 -> a1 -> ... Each node links to
        # its IMMEDIATE successor (never bridged), keeping unknown-code nodes.
        chain: list[tuple[str, str]] = [(lang_code, lemma)]
        for _rel, sl, sm, _tr, _gl, _recon in ancestry:
            chain.append((sl, sm))

        for i in range(len(chain)):
            cl, clem = chain[i]
            if i >= 1:
                _rel, _sl, _sm, tr, gl, recon = ancestry[i - 1]
                cnid = self._ensure_node(ctx, cl, clem, reconstructed=recon)
                anode = ctx.nodes[cnid]
                anode.transliteration = anode.transliteration or tr
                anode.gloss = anode.gloss or gl
            if i + 1 < len(chain):
                pl, plem = chain[i + 1]
                rel = ancestry[i][0]
                ctx.edges.append(RawEtymologyEdge(
                    node_id=_node_id(cl, clem),
                    lemma=normalize_lemma(clem),
                    lang_code=cl,
                    lang_qid=_LANG_QID.get(cl),
                    relation=rel,
                    parent_id=_node_id(pl, plem),
                    source="wiktextract",
                    source_entry_id=node.source_entry_id if i == 0 else None,
                    citation=f"wiktextract:{rec.etymology_text or ''}".strip(":") or None,
                ))

        # Extend the chain by recursing into the oldest ancestor's own record.
        if len(chain) >= 2:
            tl, tlem = chain[-1]
            self._process(tl, tlem, depth + 1, ctx)

        return nid

    def _add_event(
        self,
        name: str,
        args: dict,
        result_nid: str,
        result_lang: str,
        result_lemma: str,
        ctx: "_WalkContext",
    ) -> None:
        relation = EVENT_TEMPLATES[name]
        comp_lang = _arg(args, "1") or result_lang
        components: list[DerivationComponent] = []
        order = 0
        i = 2
        while True:
            comp = _arg(args, str(i))
            i += 1
            if comp is None:
                # Allow a small gap (named args can interleave) but stop after it.
                if i > 12:
                    break
                continue
            cnid = self._ensure_node(ctx, comp_lang, comp)
            role = "affix" if (comp.startswith("-") or comp.endswith("-")) else "stem"
            components.append(DerivationComponent(node_id=cnid, role=role, order=order))
            # Pairwise edge: result is derived from each component.
            ctx.edges.append(RawEtymologyEdge(
                node_id=result_nid,
                lemma=result_lemma,
                lang_code=result_lang,
                lang_qid=_LANG_QID.get(result_lang),
                relation=relation,
                parent_id=cnid,
                source="wiktextract",
            ))
            order += 1
        if components:
            ctx.events.append(DerivationEvent(
                result_id=result_nid,
                components=components,
                relation=relation,
                source="wiktextract",
                confidence=0.9,
            ))


class _WalkContext:
    def __init__(self) -> None:
        self.nodes: dict[str, RawNode] = {}
        self.edges: list[RawEtymologyEdge] = []
        self.events: list[DerivationEvent] = []
        self.diagnostics: list[str] = []
        self.visited: set[tuple[str, str]] = set()
