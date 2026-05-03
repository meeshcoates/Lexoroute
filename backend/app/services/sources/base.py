from typing import Protocol, runtime_checkable
from app.models.etymology import RawEtymologyEdge


@runtime_checkable
class EtymologySource(Protocol):
    async def fetch_edges(self, word: str, lang_code: str) -> list[RawEtymologyEdge]:
        ...
