from __future__ import annotations
from pydantic import BaseModel


class RawEtymologyEdge(BaseModel):
    node_id: str
    lemma: str
    lang_qid: str
    parent_id: str | None
    source: str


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
