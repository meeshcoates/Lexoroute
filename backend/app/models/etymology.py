from __future__ import annotations
from pydantic import BaseModel


class RawEtymologyEdge(BaseModel):
    node_id: str
    lemma: str
    # Optional/derived: unknown or reconstructed-only language codes (e.g. `zxx`,
    # or a code with no Wikidata entity) have no QID. The node is still emitted
    # with its `lang_code`; we never bridge across it or drop it (roadmap Phase 3).
    lang_qid: str | None = None
    parent_id: str | None
    source: str
    lang_code: str | None = None
    relation: str = "inherited"
    citation: str | None = None
    source_entry_id: str | None = None


class RawNode(BaseModel):
    node_id: str
    lemma: str
    lang_qid: str | None = None
    lang_code: str | None = None
    source_entry_id: str | None = None
    # Phase 3: provenance-backed reconstructed/template-only forms are legitimate
    # nodes. `kind` classifies them; reconstructed/template_only carry lower
    # confidence but are NEVER dropped.
    kind: str = "normal"  # "normal" | "reconstructed" | "template_only" | "unknown"
    confidence: float = 1.0
    citation: str | None = None
    # Phase 3: lexical metadata captured from Wiktextract (sounds / tr=).
    ipa: str | None = None
    transliteration: str | None = None
    gloss: str | None = None


class DerivationComponent(BaseModel):
    node_id: str
    role: str  # "stem" | "affix" | "element"
    order: int


class DerivationEvent(BaseModel):
    result_id: str
    components: list[DerivationComponent]
    relation: str = "compound"  # "compound" | "affix" | "blend"
    source: str | None = None
    confidence: float = 1.0
    citation: str | None = None


class RawEtymologyResult(BaseModel):
    nodes: list[RawNode] = []
    edges: list[RawEtymologyEdge]
    events: list[DerivationEvent] = []
    diagnostics: list[str] = []


class GraphNode(BaseModel):
    id: str
    lemma: str
    language: str
    language_qid: str | None = None
    lang_code: str | None = None
    coordinates: tuple[float, float] | None = None
    era: int | None = None
    source: str
    # Phase 3: lexical metadata (populated by the Wiktextract source).
    ipa: str | None = None
    transliteration: str | None = None
    gloss: str | None = None
    confidence: float = 1.0


class GraphEdge(BaseModel):
    source_id: str
    target_id: str
    relation: str = "inherited"
    citation: str | None = None
    source: str | None = None
    confidence: float = 1.0


class GraphResponse(BaseModel):
    word: str
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    root_ids: list[str]
    node_count: int
    # Phase 3: n-ary derivation events (compound/affix/blend). The same
    # information is ALSO emitted as pairwise `relation=compound` edges so the
    # existing edge-based renderer shows components; the structured events here
    # feed the Phase-5 n-ary event UI.
    events: list[DerivationEvent] = []
    diagnostics: list[str] = []


class EtymologyNode(BaseModel):
    id: str
    lemma: str
    language: str
    language_qid: str
    coordinates: tuple[float, float] | None
    era: int | None
    source: str
    children: list[EtymologyNode] = []
    historical_note: str | None = None
    # Phase 4: lexical metadata carried from the v2 graph so map popups show
    # IPA / transliteration / gloss for tree-derived (atlas) nodes too.
    ipa: str | None = None
    transliteration: str | None = None
    gloss: str | None = None


class EtymologyResponse(BaseModel):
    word: str
    root: EtymologyNode
    node_count: int
    story: str | None = None


EtymologyNode.model_rebuild()


class FamilyEntry(BaseModel):
    lang: str
    is_primary: bool
    data: EtymologyResponse


class FamilyResponse(BaseModel):
    entries: list[FamilyEntry]
    status: str  # "expanding" | "done"


class SenseCandidate(BaseModel):
    """One pickable sense for the Phase-4 interactive disambiguation flow.

    Sourced from the Wiktextract index. `etymology_group` is the etymology-mode
    collapsing key (the Wiktextract `etymology_number`, "1"/"2"/…): senses that
    share an etymology become one option in Etymology mode, while Atlas mode can
    present them per-sense (roadmap Phase 4)."""
    sense_id: str
    pos: str | None = None
    gloss: str | None = None
    etymology_group: str
    ipa: str | None = None
    transliteration: str | None = None


class SensesResponse(BaseModel):
    word: str
    lang: str
    senses: list[SenseCandidate] = []


class RecentSearch(BaseModel):
    word: str
    lang: str
    source: str
    count: int
    searched_at_ms: int


class RecentSearchesResponse(BaseModel):
    searches: list[RecentSearch]
