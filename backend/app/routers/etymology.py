from fastapi import APIRouter, HTTPException, Query, Request
import httpx

from app.config import settings
from app.limiter import limiter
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

_llm_source = None
if settings.openai_api_key:
    from app.services.sources.llm import LLMSource
    _llm_source = LLMSource(api_key=settings.openai_api_key, model=settings.openai_model)


def _is_non_llm_request(request: Request) -> bool:
    return request.query_params.get("source", "combined") != "llm"


def _is_llm_request(request: Request) -> bool:
    return request.query_params.get("source", "combined") == "llm"


@router.get("/etymology", response_model=EtymologyResponse)
@limiter.limit(
    settings.rate_limit_api,
    exempt_when=_is_llm_request,
)
@limiter.limit(
    settings.rate_limit_ai,
    error_message="AI lookup rate limit exceeded. Please try again shortly.",
    exempt_when=_is_non_llm_request,
)
async def etymology(
    request: Request,
    word: str = Query(..., min_length=1, max_length=100),
    lang: str = Query(default="en", min_length=2, max_length=10),
    source: str = Query(default="combined", pattern="^(combined|wikidata|wiktionary|llm)$"),
) -> EtymologyResponse:
    if source == "llm" and len(word.strip()) > 50:
        raise HTTPException(status_code=422, detail="Word must be 50 characters or fewer for AI lookup")
    if source == "llm":
        if _llm_source is None:
            raise HTTPException(status_code=503, detail="LLM source not configured (add OPENAI_API_KEY to .env)")
        result = await _llm_source.build_response(word.lower().strip(), lang)
    else:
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
            detail=f"No etymology found for '{word}' in language '{lang}'",
        )

    return result
