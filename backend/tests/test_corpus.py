"""Phase 0 corpus — encodes known-bad cases with xfail markers.

Each test represents a *real* correctness defect documented in the plan.
Tests marked xfail(strict=True) must remain xfail until the named phase
flips them to passing; an unexpected pass is also a failure (catches
accidental fixes that haven't been verified end-to-end).

Phase reference tags so it's easy to grep which tests a phase should flip:
  [Phase 1f] - language registry / false-QID removal
  [Phase 3]  - Wiktextract / no-bridging / Semitic ancestry
"""
from __future__ import annotations

import pytest

from app.services.sources.wiktionary import _parse_chain, _LANG_QID


# ---------------------------------------------------------------------------
# Inline wikitext fixtures
# ---------------------------------------------------------------------------

_SALT_EN = """\
==English==
===Etymology===
From {{inh|en|ang|sealt}}, from {{inh|ang|gem-pro|*saltą}}, \
from {{inh|gem-pro|ine-pro|*séh₂ls}}.
Cognate with {{cog|la|sāl}}, {{cog|grc|ἅλς}}.
"""

_SALZ_DE = """\
==German==
===Etymology===
From {{inh|de|gmh|salz}}, from {{inh|gmh|goh|salz}}, \
from {{inh|goh|gem-pro|*saltą}}.
"""

# Minimal Arabic wikitext reaching Classical Arabic and (ideally) Proto-Semitic.
# sem-pro has no entry in _LANG_QID, so the chain currently truncates there.
_MILH_AR = """\
==Arabic==
===Etymology===
From {{inh|ar|ar-cls|ملح}}, from {{inh|ar-cls|sem-pro|*milḥ-}}.
"""

# Wiktionary wikitext for Classical Syriac (syc) — currently mapped to Old Persian
_LEBBABH_SYC = """\
==Classical Syriac==
===Etymology===
From {{inh|syc|arc|לבב}}.
"""

# Wikitext for Bactrian (xbc) — currently mapped to Persian coords
_BACTRIAN = """\
==Bactrian==
===Etymology===
From {{inh|xbc|ira-pro|*farna-}}.
"""


# ---------------------------------------------------------------------------
# Tests that PASS immediately (verifying correct behaviour already exists)
# ---------------------------------------------------------------------------

def test_salt_latin_is_not_a_parent():
    """Latin *sāl* must not appear as a parent of English *salt*.

    It appears only inside {{cog|la|sāl}}, which _ETY_RE deliberately ignores
    (only inh/der/bor are captured).  If this fails, something re-introduced
    Latin as a parent edge.
    """
    edges = _parse_chain("salt", "en", _SALT_EN)
    lang_qids = {e.lang_qid for e in edges}
    # Q397 is the Wikidata QID for Latin — must not appear as a node
    assert "Q397" not in lang_qids, \
        "Latin (Q397) appeared as a node — it should be a cognate only, never a parent"


def test_salt_germanic_chain_present():
    """English *salt* must have Old English and Proto-Germanic ancestors."""
    edges = _parse_chain("salt", "en", _SALT_EN)
    qids = {e.lang_qid for e in edges}
    assert "Q42365" in qids, "Old English (Q42365) must be in the chain"
    assert "Q35219" in qids, "Proto-Germanic (Q35219) must be in the chain"


def test_salz_germanic_chain_present():
    """German *Salz* must have Middle High German and Old High German in its chain."""
    edges = _parse_chain("Salz", "de", _SALZ_DE)
    qids = {e.lang_qid for e in edges}
    assert "Q188044" in qids, "Middle High German (Q188044) must be in the chain"
    assert "Q35218" in qids, "Old High German (Q35218) must be in the chain"


def test_wiktionary_multiple_etymology_sections_stay_distinct():
    """Same lemma/language in Etymology 1 and 2 must not collapse to one node."""
    wikitext = (
        "==English==\n"
        "===Etymology 1===\n"
        "From {{inh|en|fro|banque}}.\n"
        "====Noun====\n"
        "===Etymology 2===\n"
        "From {{bor|en|it|banca}}.\n"
        "====Noun====\n"
    )
    edges = _parse_chain("bank", "en", wikitext)
    bank_edges = [e for e in edges if e.lemma == "bank" and e.lang_code == "en"]

    assert len(bank_edges) == 2
    assert {e.source_entry_id for e in bank_edges} == {
        "wiktionary:en:bank#Etymology_1",
        "wiktionary:en:bank#Etymology_2",
    }
    assert len({e.node_id for e in bank_edges}) == 2
    assert {e.relation for e in bank_edges} == {"inherited", "borrowed"}


# ---------------------------------------------------------------------------
# [Phase 1f] Language-identity / false-QID tests
# ---------------------------------------------------------------------------

def test_classical_syriac_has_own_qid():
    """Classical Syriac should map to its own QID (Q33538), not Old Persian's Q9168."""
    qid = _LANG_QID.get("syc")
    assert qid == "Q33538", f"syc should map to Q33538 (Classical Syriac); got {qid!r}"


def test_bactrian_has_own_qid():
    """Bactrian should map to its own QID (Q756651), not modern Persian's Q9129."""
    qid = _LANG_QID.get("xbc")
    assert qid == "Q756651", f"xbc should map to Q756651 (Bactrian); got {qid!r}"


def test_classical_armenian_has_own_qid():
    """Classical Armenian should map to its own QID (Q181074), not Hebrew's Q9288."""
    qid = _LANG_QID.get("xcl")
    assert qid == "Q181074", f"xcl should map to Q181074 (Classical Armenian); got {qid!r}"


def test_old_east_slavic_has_own_qid():
    """Old East Slavic should have its own QID (Q35228), not modern Russian's Q7918."""
    qid = _LANG_QID.get("orv")
    assert qid == "Q35228", f"orv should map to Q35228 (Old East Slavic); got {qid!r}"


# ---------------------------------------------------------------------------
# [Phase 3] Semitic ancestry chain
# ---------------------------------------------------------------------------

@pytest.mark.xfail(
    strict=True,
    reason="[Phase 3] sem-pro has no QID in _LANG_QID; ملح chain truncates before Proto-Semitic",
)
def test_milh_reaches_proto_semitic():
    """Arabic *ملح* must trace back to Proto-Semitic (sem-pro).

    Currently fails because sem-pro is absent from _LANG_QID and the parser
    bridge logic skips unknown codes rather than keeping the node.
    """
    edges = _parse_chain("ملح", "ar", _MILH_AR)
    # sem-pro Wikidata QID is unknown — Phase 3 adds it to the registry.
    # Assert a Proto-Semitic node is present by checking lemma or node_id.
    assert any("milḥ" in e.lemma or "sem-pro" in e.node_id for e in edges), \
        "Expected a Proto-Semitic node in the chain"


# ---------------------------------------------------------------------------
# [Phase 3] Bridge-suppression — known existing bug
# ---------------------------------------------------------------------------

@pytest.mark.xfail(
    strict=True,
    reason="[Phase 3] Parser bridges across unknown intermediate codes: "
           "en→ang directly when zxx sits between them (wiktionary.py:204-212)",
)
def test_parser_does_not_bridge_over_unknown_intermediate_code():
    """A chain A→B(unknown QID)→C(known QID) must NOT produce A→C.

    Current (buggy) behaviour: when B has no QID the parser's forward walk
    skips B and assigns C as A's parent, fabricating an ancestry edge.

    Expected behaviour: A's parent_id should NOT point to C — either A has no
    parent, or B is emitted as a node with no QID/coordinates, but A must not
    be directly linked to C.

    Wikitext: en → zxx(no QID) → ang(Q42365)
    Current result: en gets parent_id = "wiktionary:ang:sealt"  (bridge)
    Correct result: en has no parent_id (or a zxx node with no QID)
    """
    wikitext = (
        "==English==\n"
        "===Etymology===\n"
        # zxx ('no linguistic content') sits between en and ang — both have QIDs
        "From {{inh|en|zxx|placeholder}}, from {{inh|zxx|ang|sealt}}.\n"
    )
    edges = _parse_chain("test", "en", wikitext)
    en_edge = next((e for e in edges if e.lang_qid == "Q1860"), None)
    assert en_edge is not None, "English node must exist"
    assert en_edge.parent_id is None or not en_edge.parent_id.endswith(":ang:sealt"), \
        "en must NOT bridge directly to ang when zxx (no QID) sits between them"
