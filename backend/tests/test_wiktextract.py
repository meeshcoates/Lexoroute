"""Phase 3 — Wiktextract ingestion + source tests.

The whole pipeline (record → index → source → graph) is exercised against a
small kaikki JSONL fixture slice whose shape mirrors real Wiktextract records
(grounded against the live kaikki "blackbird" record). The download/resume
network plumbing in the ingest script is intentionally NOT exercised here.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.scripts.ingest_wiktextract import build_index, extract_entry, iter_jsonl
from app.services.graph_builder import build_graph
from app.services.wiktextract_index import WiktextractIndex, normalize_lemma, template_refs
from app.services.sources.wiktextract import WiktextractSource

FIXTURE = Path(__file__).parent / "fixtures" / "wiktextract_sample.jsonl"


@pytest.fixture(scope="module")
def fixture_records() -> list[dict]:
    return list(iter_jsonl(FIXTURE))


@pytest.fixture()
def index_path(tmp_path) -> str:
    """A fresh SQLite index built from the fixture (default langs include en/ar)."""
    db = tmp_path / "wx.sqlite"
    build_index(
        input_path=FIXTURE,
        db_path=db,
        langs=["en", "ar"],
        required_ancestor_langs=["enm", "ang", "ar-cls", "sem-pro"],
    )
    return str(db)


@pytest.fixture()
def source(index_path) -> WiktextractSource:
    return WiktextractSource(index_path=index_path)


# ---------------------------------------------------------------------------
# Field-contract — guards against upstream Wiktextract schema drift.
# Must hold before /api/senses (Phase 4) is implemented.
# ---------------------------------------------------------------------------

def test_field_contract(fixture_records):
    """Every dependency we rely on is present in the records we parse."""
    assert fixture_records, "fixture must contain records"
    for rec in fixture_records:
        assert rec.get("word"), "record needs `word`"
        assert rec.get("lang_code"), "record needs `lang_code`"
        # senses with glosses (POS via `pos`)
        assert "pos" in rec
        assert rec.get("senses"), f"{rec['word']} needs senses"
        assert rec["senses"][0].get("glosses"), f"{rec['word']} sense needs glosses"
        # grouping field: etymology_text present (etymology_number where multi-ety)
        assert "etymology_text" in rec
        # etymology_templates: list of {name, args(dict keyed by '1','2'…), expansion}
        for tmpl in rec.get("etymology_templates", []):
            assert tmpl.get("name"), "template needs a name"
            assert isinstance(tmpl.get("args"), dict), "template args must be a dict"


def test_blackbird_template_shape(fixture_records):
    rec = next(r for r in fixture_records if r["word"] == "blackbird")
    names = [t["name"] for t in rec["etymology_templates"]]
    assert "inh" in names and "compound" in names
    compound = next(t for t in rec["etymology_templates"] if t["name"] == "compound")
    # args keyed by numeric strings, 1 = lang, 2.. = components
    assert compound["args"]["1"] == "en"
    assert compound["args"]["2"] == "black"
    assert compound["args"]["3"] == "bird"


# ---------------------------------------------------------------------------
# Index round-trip + ancestry-aware two-pass ingest.
# ---------------------------------------------------------------------------

def test_index_roundtrip(index_path):
    idx = WiktextractIndex(index_path)
    assert idx.exists()
    entries = idx.get("en", "blackbird")
    assert len(entries) == 1
    assert len(entries[0].etymology_templates) == 2
    assert entries[0].ipa == "/ˈblakbəːd/"


def test_index_normalizes_reconstruction_star(index_path):
    """A `*milḥ-` template target resolves to the `milḥ-` record (leading * stripped)."""
    idx = WiktextractIndex(index_path)
    assert idx.get("sem-pro", "*milḥ-"), "star-prefixed lookup must hit the record"
    assert idx.get("sem-pro", "milḥ-"), "bare lookup must hit the same record"


def test_template_refs_collects_ancestors(fixture_records):
    rec = next(r for r in fixture_records if r["word"] == "blackbird")
    refs = template_refs(rec["etymology_templates"])
    assert ("enm", "blakebird") in refs
    assert ("en", "black") in refs
    assert ("en", "bird") in refs


def test_two_pass_follows_ancestors_outside_langs(tmp_path):
    """Pass 2+ must import referenced ancestors even when their language is not
    in `langs` and not pre-listed in required_ancestor_langs."""
    db = tmp_path / "wx2.sqlite"
    stats = build_index(
        input_path=FIXTURE,
        db_path=db,
        langs=["ar"],                 # only Arabic as a source language…
        required_ancestor_langs=[],   # …and NO pre-listed ancestor codes
    )
    idx = WiktextractIndex(db)
    # ar:ملح references ar-cls, which references sem-pro — both must be pulled in
    # by following etymology_templates across re-streaming passes.
    assert idx.get("ar-cls", "ملح"), "Classical Arabic ancestor must be imported"
    assert idx.get("sem-pro", "milḥ-"), "Proto-Semitic ancestor must be imported"
    assert stats["ancestors"] >= 2


def test_index_keeps_all_etymologies(index_path):
    """Multi-etymology words keep every distinct etymology_number — the ingest
    must NOT collapse them to whichever record streamed first (the 'salt' bug)."""
    idx = WiktextractIndex(index_path)
    entries = idx.get("en", "date")
    assert len(entries) == 2, "both etymologies of 'date' must be indexed"
    assert {e.etymology_number for e in entries} == {"1", "2"}


async def test_pick_entry_traces_lowest_etymology_deterministically(source):
    """With two etymologies present, the source traces #1 deterministically and
    flags the ambiguity in diagnostics (sense disambiguation is Phase 4)."""
    result = await source.fetch_edges("date", "en")
    lemmas = {n.lemma for n in result.nodes}
    assert "date-fruit" in lemmas, "etymology #1 (date-fruit) must be the traced chain"
    assert "date-time" not in lemmas, "etymology #2 must not be merged into the same graph"
    assert any("multiple_etymologies" in d and "en:date" in d for d in result.diagnostics)


def test_extract_entry_pulls_ipa_and_gloss(fixture_records):
    rec = next(r for r in fixture_records if r["word"] == "ملح" and r["lang_code"] == "ar")
    entry = extract_entry(rec)
    assert entry.ipa == "/malħ/"
    assert entry.transliteration == "milḥ"
    assert entry.gloss == "salt"


# ---------------------------------------------------------------------------
# Source → graph: the Phase-3 verification cases.
# ---------------------------------------------------------------------------

async def test_milh_reaches_proto_semitic_via_index(source):
    """ملح traces ar → Classical Arabic → Proto-Semitic across split records."""
    result = await source.fetch_edges("ملح", "ar")
    graph = build_graph(result, word="ملح")
    proto = [n for n in graph.nodes if n.lang_code == "sem-pro"]
    assert proto, "Proto-Semitic node must be present"
    assert proto[0].language == "Proto-Semitic"
    # The chain is connected: there is an edge into the Proto-Semitic node.
    assert any(e.target_id == proto[0].id for e in graph.edges)


async def test_milh_proto_semitic_node_is_reconstructed(source):
    """The Proto-Semitic node comes from a `*`-prefixed template → kind=reconstructed."""
    result = await source.fetch_edges("ملح", "ar")
    recon = [n for n in result.nodes if n.lang_code == "sem-pro"]
    assert recon and recon[0].kind == "reconstructed"
    assert recon[0].confidence < 1.0


async def test_milh_headword_has_ipa_and_translit(source):
    result = await source.fetch_edges("ملح", "ar")
    graph = build_graph(result, word="ملح")
    head = next(n for n in graph.nodes if n.lang_code == "ar" and n.lemma == "ملح")
    assert head.ipa == "/malħ/"
    assert head.transliteration == "milḥ"


async def test_blackbird_is_an_nary_compound(source):
    result = await source.fetch_edges("blackbird", "en")
    graph = build_graph(result, word="blackbird")

    # Structured n-ary event present.
    assert graph.events, "blackbird must carry a derivation event"
    compound = next(e for e in graph.events if e.relation == "compound")
    comp_ids = {c.node_id for c in compound.components}
    comp_lemmas = {n.lemma for n in graph.nodes if n.id in comp_ids}
    assert comp_lemmas == {"black", "bird"}

    # Same info also surfaced as pairwise compound edges (existing renderer).
    compound_edges = [e for e in graph.edges if e.relation == "compound"]
    assert len(compound_edges) == 2


async def test_unknown_intermediate_code_is_kept_not_bridged(source):
    """gizmo: en → zxx(unknown) → ang. en must link to zxx, never bridge to ang."""
    result = await source.fetch_edges("gizmo", "en")
    graph = build_graph(result, word="gizmo")

    zxx = [n for n in graph.nodes if n.lang_code == "zxx"]
    assert zxx, "unknown-code (zxx) node must be kept"
    assert zxx[0].language_qid is None, "unknown code has no QID"

    head = next(n for n in graph.nodes if n.lang_code == "en" and n.lemma == "gizmo")
    head_targets = [e.target_id for e in graph.edges if e.source_id == head.id]
    ang = [n for n in graph.nodes if n.lang_code == "ang"]
    assert zxx[0].id in head_targets, "gizmo must link to the zxx node"
    if ang:
        assert ang[0].id not in head_targets, "gizmo must NOT bridge directly to Old English"


async def test_missing_index_degrades_gracefully(tmp_path):
    """A source pointed at a non-existent index returns empty + a diagnostic, never raises."""
    src = WiktextractSource(index_path=str(tmp_path / "does-not-exist.sqlite"))
    result = await src.fetch_edges("salt", "en")
    assert result.edges == []
    assert result.nodes == []
    assert result.diagnostics


async def test_stale_index_version_degrades_gracefully(index_path):
    """An index whose recorded version != INDEX_VERSION is rejected (empty +
    diagnostic), not silently misread."""
    import sqlite3

    conn = sqlite3.connect(index_path)
    conn.execute("UPDATE meta SET value = '999' WHERE key = 'index_version'")
    conn.commit()
    conn.close()

    src = WiktextractSource(index_path=index_path)
    result = await src.fetch_edges("blackbird", "en")
    assert result.edges == []
    assert any("version" in d.lower() for d in result.diagnostics)


# ---------------------------------------------------------------------------
# Phase 4: /api/senses — sense candidates from the index for the picker.
# ---------------------------------------------------------------------------

async def test_list_senses_groups_by_etymology(source):
    senses = await source.list_senses("date", "en")
    assert sorted({s.etymology_group for s in senses}) == ["1", "2"], \
        "two etymologies of 'date' must surface as two sense groups"
    assert {s.gloss for s in senses} == {
        "the sweet, edible fruit of the date palm",
        "a specified point or period in time",
    }
    # Deterministic order: etymology group 1 before 2.
    assert [s.etymology_group for s in senses] == ["1", "2"]


async def test_list_senses_single_etymology(source):
    senses = await source.list_senses("blackbird", "en")
    assert len(senses) == 1
    assert senses[0].etymology_group == "1"
    assert senses[0].pos == "noun"


async def test_list_senses_missing_word_is_empty(source):
    assert await source.list_senses("zzznotaword", "en") == []


async def test_list_senses_empty_when_index_missing(tmp_path):
    src = WiktextractSource(index_path=str(tmp_path / "none.sqlite"))
    assert await src.list_senses("date", "en") == []


def test_senses_endpoint_returns_candidates(monkeypatch, index_path):
    from fastapi.testclient import TestClient
    from app.main import app
    import app.routers.etymology as ety

    monkeypatch.setattr(ety, "_wiktextract", WiktextractSource(index_path=index_path))
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/senses", params={"word": "date", "lang": "en"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["word"] == "date"
    assert sorted({s["etymology_group"] for s in body["senses"]}) == ["1", "2"]


async def test_fetch_edges_sense_selects_etymology(source):
    """?sense=<group> traces that specific etymology of the head word."""
    two = await source.fetch_edges("date", "en", sense="2")
    lemmas2 = {n.lemma for n in two.nodes}
    assert "date-time" in lemmas2 and "date-fruit" not in lemmas2

    one = await source.fetch_edges("date", "en", sense="1")
    lemmas1 = {n.lemma for n in one.nodes}
    assert "date-fruit" in lemmas1 and "date-time" not in lemmas1


async def test_fetch_edges_sense_none_uses_default(source):
    """No sense → deterministic default (lowest etymology number = #1)."""
    result = await source.fetch_edges("date", "en")
    lemmas = {n.lemma for n in result.nodes}
    assert "date-fruit" in lemmas and "date-time" not in lemmas


async def test_fetch_edges_unknown_sense_falls_back(source):
    """A non-existent group falls back to the default rather than erroring/empty."""
    result = await source.fetch_edges("date", "en", sense="99")
    assert any(n.lemma == "date-fruit" for n in result.nodes)


def test_v2_sense_param_traces_chosen_etymology(monkeypatch, index_path):
    from fastapi.testclient import TestClient
    from app.main import app
    import app.routers.etymology as ety

    monkeypatch.setitem(ety._SOURCES, "wiktextract", WiktextractSource(index_path=index_path))
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get(
        "/api/etymology/v2",
        params={"word": "date", "lang": "en", "source": "wiktextract", "sense": "2"},
    )
    assert resp.status_code == 200
    lemmas = {n["lemma"] for n in resp.json()["nodes"]}
    assert "date-time" in lemmas and "date-fruit" not in lemmas


def test_senses_endpoint_empty_without_index(monkeypatch, tmp_path):
    """No index → 200 with empty senses (frontend traces silently), never 404/500."""
    from fastapi.testclient import TestClient
    from app.main import app
    import app.routers.etymology as ety

    monkeypatch.setattr(ety, "_wiktextract", WiktextractSource(index_path=str(tmp_path / "none.sqlite")))
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/senses", params={"word": "date", "lang": "en"})
    assert resp.status_code == 200
    assert resp.json()["senses"] == []


def test_normalize_lemma_is_conservative():
    # NFC + trim + strip leading * ; never case/diacritic fold.
    assert normalize_lemma("  *saltą ") == "saltą"
    assert normalize_lemma("Salz") == "Salz"          # case preserved
    assert normalize_lemma("ملح") == "ملح"            # diacritics preserved


# ---------------------------------------------------------------------------
# combined + Wiktextract merge (the Phase-3 combined-merge integration).
# ---------------------------------------------------------------------------

class _EmptySource:
    async def fetch_edges(self, word, lang_code):
        from app.models.etymology import RawEtymologyResult
        return RawEtymologyResult(edges=[])


class _WiktionaryMilh:
    """A wiktionary stub that also returns an `ar:ملح` node — a *different*
    source_entry_id than wiktextract, so it must stay a parallel node until the
    Phase-4 rekey (it must NOT crash or silently overwrite)."""
    async def fetch_edges(self, word, lang_code):
        from app.models.etymology import RawEtymologyEdge, RawEtymologyResult
        return RawEtymologyResult(edges=[RawEtymologyEdge(
            node_id="wiktionary:ar:ملح#Etymology_1",
            lemma="ملح", lang_code="ar", lang_qid="Q13955",
            relation="inherited", parent_id=None, source="wiktionary",
            source_entry_id="wiktionary:ar:ملح#Etymology_1",
        )])


async def test_combined_includes_wiktextract_when_enabled(monkeypatch, index_path):
    import app.services.sources.combined as combined_mod

    monkeypatch.setattr(combined_mod.settings, "wiktextract_enabled", True)
    monkeypatch.setattr(combined_mod, "_wiktextract", WiktextractSource(index_path=index_path))
    monkeypatch.setattr(combined_mod, "_wiktionary", _EmptySource())
    monkeypatch.setattr(combined_mod, "_wikidata", _EmptySource())

    result = await combined_mod.CombinedSource().fetch_edges("ملح", "ar")
    graph = build_graph(result, word="ملح")
    # Wiktextract's nodes + events flow through the combined merge.
    assert any(n.lang_code == "sem-pro" for n in graph.nodes), "Proto-Semitic must survive the merge"
    # Referential integrity: every edge endpoint is a real node.
    node_ids = {n.id for n in graph.nodes}
    for e in graph.edges:
        assert e.source_id in node_ids and e.target_id in node_ids


async def test_combined_keeps_cross_source_homographs_parallel(monkeypatch, index_path):
    """wiktextract `ar:ملح` and wiktionary `ar:ملح` have different source_entry_ids,
    so in the provisional (pre-sense) model they stay separate nodes — the merge
    must produce a coherent graph, not crash or collapse them."""
    import app.services.sources.combined as combined_mod

    monkeypatch.setattr(combined_mod.settings, "wiktextract_enabled", True)
    monkeypatch.setattr(combined_mod, "_wiktextract", WiktextractSource(index_path=index_path))
    monkeypatch.setattr(combined_mod, "_wiktionary", _WiktionaryMilh())
    monkeypatch.setattr(combined_mod, "_wikidata", _EmptySource())

    result = await combined_mod.CombinedSource().fetch_edges("ملح", "ar")
    graph = build_graph(result, word="ملح")
    ar_milh = [n for n in graph.nodes if n.lang_code == "ar" and n.lemma == "ملح"]
    assert len(ar_milh) == 2, "distinct source_entry_ids → parallel nodes (Phase-4 rekey merges them)"
    assert any(n.lang_code == "sem-pro" for n in graph.nodes)
    node_ids = {n.id for n in graph.nodes}
    for e in graph.edges:  # no dangling edges
        assert e.source_id in node_ids and e.target_id in node_ids
