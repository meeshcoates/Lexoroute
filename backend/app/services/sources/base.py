from typing import Protocol, runtime_checkable
from app.models.etymology import RawEtymologyResult


@runtime_checkable
class EtymologySource(Protocol):
    async def fetch_edges(
        self, word: str, lang_code: str, sense: str | None = None
    ) -> RawEtymologyResult:
        # `sense` (Phase 4) selects a specific etymology group for the searched
        # word; sources without sense data ignore it.
        ...
