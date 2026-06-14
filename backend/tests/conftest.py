"""Shared fixtures and helpers for the Lexoroute backend test suite."""
from __future__ import annotations

import pytest

from app.models.etymology import RawEtymologyEdge


def make_edge(
    lemma: str,
    lang_qid: str,
    *,
    parent_id: str | None = None,
    source: str = "test",
    node_id: str | None = None,
    lang_code: str | None = None,
    relation: str = "inherited",
    citation: str | None = None,
    source_entry_id: str | None = None,
) -> RawEtymologyEdge:
    """Convenience factory for RawEtymologyEdge in tests."""
    return RawEtymologyEdge(
        node_id=node_id or f"{source}:{lang_qid}:{lemma}",
        lemma=lemma,
        lang_qid=lang_qid,
        parent_id=parent_id,
        source=source,
        lang_code=lang_code,
        relation=relation,
        citation=citation,
        source_entry_id=source_entry_id,
    )
