from fastapi import APIRouter, HTTPException, Query
import httpx

from app.models.etymology import EtymologyResponse
from app.services.etymology_service import get_etymology
from app.services.sources.combined import CombinedSource
from app.services.sources.base import EtymologySource
from app.services.sources.wikidata import WikidataSource
from app.services.sources.wiktionary import WiktionarySource

router = APIRouter(prefix="/api")

_SOURCES: dict[str, EtymologySource] = {
    "combined": CombinedSource(),
    "wikidata": WikidataSource(),
    "wiktionary": WiktionarySource(),
}


@router.get("/etymology", response_model=EtymologyResponse)
async def etymology(
    word: str = Query(..., min_length=1, max_length=100),
    lang: str = Query(default="en", min_length=2, max_length=10),
    source: str = Query(default="combined", pattern="^(combined|wikidata|wiktionary)$"),
) -> EtymologyResponse:
    src = _SOURCES[source]
    try:
        result = await get_etymology(word=word.lower().strip(), lang_code=lang, source=src)
    except httpx.TimeoutException:
        raise HTTPException(status_code=408, detail="Wikidata query timed out")
    except httpx.HTTPStatusError as e:
        raise HTTPException(status_code=502, detail=f"Wikidata error: {e.response.status_code}")

    if result is None:
        raise HTTPException(
            status_code=404,
            detail=f"No lexeme found for '{word}' in language '{lang}'",
        )

    return result
