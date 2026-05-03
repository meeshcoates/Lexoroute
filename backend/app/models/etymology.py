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


class EtymologyResponse(BaseModel):
    word: str
    root: EtymologyNode
    node_count: int


EtymologyNode.model_rebuild()
