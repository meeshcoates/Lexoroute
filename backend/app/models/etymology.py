from __future__ import annotations
from pydantic import BaseModel


class RawEtymologyEdge(BaseModel):
    node_id: str
    lemma: str
    lang_qid: str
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


class DerivationComponent(BaseModel):
    node_id: str
    role: str  # "stem" | "affix" | "element"
    order: int


class DerivationEvent(BaseModel):
    result_id: str
    components: list[DerivationComponent]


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


class GraphEdge(BaseModel):
    source_id: str
    target_id: str
    relation: str = "inherited"
    citation: str | None = None


class GraphResponse(BaseModel):
    word: str
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    root_ids: list[str]
    node_count: int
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


class RecentSearch(BaseModel):
    word: str
    lang: str
    source: str
    count: int
    searched_at_ms: int


class RecentSearchesResponse(BaseModel):
    searches: list[RecentSearch]
