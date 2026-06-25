"""Translation Atlas tests for the on-the-fly cross-language family."""
from __future__ import annotations

from app.models.etymology import RawEtymologyEdge, RawEtymologyResult
from app.services.atlas import build_atlas


class _FakeTranslator:
    def __init__(self, mapping: dict[str, list[str]]) -> None:
        self.mapping = mapping

    async def translate_bulk(self, word, source_lang, target_langs):
        return {l: c for l, c in self.mapping.items() if l in target_langs}


class _FakeSource:
    """Returns a one-node tree for whatever word/lang it's asked about."""
    async def fetch_edges(self, word, lang_code, sense=None):
        return RawEtymologyResult(edges=[RawEtymologyEdge(
            node_id=f"x:{lang_code}:{word}", lemma=word, lang_code=lang_code,
            lang_qid="Q1", parent_id=None, source="test",
        )])


async def test_build_atlas_traces_each_translation():
    translator = _FakeTranslator({"de": ["Salz"], "fr": ["sel"]})
    fam = await build_atlas("salt", "en", _FakeSource(), translator, ["en", "de", "fr"])
    assert {e.lang for e in fam.entries} == {"de", "fr"}
    assert fam.status == "done"
    de = next(e for e in fam.entries if e.lang == "de")
    assert de.data.root.lemma == "Salz"


async def test_build_atlas_excludes_primary_lang():
    """The searched language is shown via the main graph, so it's omitted here."""
    translator = _FakeTranslator({"en": ["salt"], "de": ["Salz"]})
    fam = await build_atlas("salt", "en", _FakeSource(), translator, ["en", "de"])
    assert {e.lang for e in fam.entries} == {"de"}
    assert all(not e.is_primary for e in fam.entries)


async def test_build_atlas_skips_self_translation():
    """A translation identical to the source word isn't a distinct atlas entry."""
    translator = _FakeTranslator({"de": ["salt"]})  # same string
    fam = await build_atlas("salt", "en", _FakeSource(), translator, ["de"])
    assert fam.entries == []


async def test_build_atlas_empty_when_no_translations():
    class _Empty:
        async def translate_bulk(self, *a):
            return {}

    fam = await build_atlas("xyz", "en", _FakeSource(), _Empty(), ["de", "fr"])
    assert fam.entries == [] and fam.status == "done"


async def test_build_atlas_falls_back_to_label_on_failed_fetch():
    """A failed/empty etymology still pins the translated word on the map
    (label-only), restoring the breadth of the old atlas."""
    class _FailSource:
        async def fetch_edges(self, word, lang_code, sense=None):
            raise RuntimeError("boom")

    translator = _FakeTranslator({"de": ["Salz"]})
    fam = await build_atlas("salt", "en", _FailSource(), translator, ["de"])
    assert len(fam.entries) == 1
    entry = fam.entries[0]
    assert entry.lang == "de"
    assert entry.data.root.lemma == "Salz"
    assert entry.data.root.source == "label"
    assert entry.data.root.coordinates is not None  # placed at German's coords


async def test_atlas_entry_carries_phonetics():
    """IPA/translit/gloss from the source's nodes survive into the tree popup."""
    from app.models.etymology import RawNode

    class _PhoneticSource:
        async def fetch_edges(self, word, lang_code, sense=None):
            nid = f"x:{lang_code}:{word}"
            return RawEtymologyResult(
                edges=[RawEtymologyEdge(
                    node_id=nid, lemma=word, lang_code=lang_code,
                    lang_qid="Q1", parent_id=None, source="test",
                )],
                nodes=[RawNode(
                    node_id=nid, lemma=word, lang_code=lang_code, lang_qid="Q1",
                    ipa="/x/", transliteration="xlit", gloss="g",
                )],
            )

    translator = _FakeTranslator({"de": ["Salz"]})
    fam = await build_atlas("salt", "en", _PhoneticSource(), translator, ["de"])
    root = next(e for e in fam.entries if e.lang == "de").data.root
    assert (root.ipa, root.transliteration, root.gloss) == ("/x/", "xlit", "g")


async def test_build_atlas_survives_translator_error():
    class _BoomTranslator:
        async def translate_bulk(self, *a):
            raise RuntimeError("sparql down")

    fam = await build_atlas("salt", "en", _FakeSource(), _BoomTranslator(), ["de"])
    assert fam.entries == [] and fam.status == "done"
