import asyncio
import logging

from fastapi import APIRouter, HTTPException, Query, Request
import httpx
from slowapi.util import get_remote_address

from app.config import settings
from app.limiter import limiter
from app.models.etymology import EtymologyResponse, FamilyResponse, GraphResponse, RecentSearchesResponse
from app.services.etymology_service import get_etymology
from app.services import graph_builder, tree_builder
from app.services.graph_cache import get_graph_cache
from app.services.sources.combined import CombinedSource
from app.services.sources.base import EtymologySource
from app.services.sources.wikidata import WikidataSource
from app.services.sources.wiktionary import WiktionarySource

log = logging.getLogger(__name__)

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

# Holds references to background tasks to prevent garbage collection
_background_tasks: set[asyncio.Task] = set()


def _get_translator(request: Request):
    return getattr(request.app.state, "translator", None)


def _rate_limit_key(request: Request) -> str:
    source = request.query_params.get("source", "combined")
    return f"{get_remote_address(request)}|{source}"


def _rate_limit_for_source(key: str) -> str:
    # Slowapi passes key_func(request) to callable limits whose parameter is named "key".
    source = key.rsplit("|", 1)[-1]
    return settings.rate_limit_ai if source == "llm" else settings.rate_limit_api


@router.get("/etymology", response_model=EtymologyResponse)
@limiter.limit(
    _rate_limit_for_source,
    key_func=_rate_limit_key,
    error_message="Rate limit exceeded. Please try again shortly.",
)
async def etymology(
    request: Request,
    word: str = Query(..., min_length=1, max_length=100),
    lang: str = Query(default="en", min_length=2, max_length=10),
    source: str = Query(default="combined", pattern="^(combined|wikidata|wiktionary|llm)$"),
) -> EtymologyResponse:
    if source == "llm" and len(word.strip()) > 50:
        raise HTTPException(status_code=422, detail="Word must be 50 characters or fewer for AI lookup")

    clean_word = word.strip()
    cache = get_graph_cache(request)
    result: EtymologyResponse | None = None

    # Cache hit
    if cache:
        try:
            result = await cache.get(clean_word, lang, source)
            if result:
                log.info("cache hit: %s [%s/%s]", clean_word, lang, source)
        except Exception:
            log.warning("graph cache read failed", exc_info=True)

    # Fetch from source on cache miss
    if result is None:
        if source == "llm":
            if _llm_source is None:
                raise HTTPException(status_code=503, detail="LLM source not configured (add OPENAI_API_KEY to .env)")
            result = await _llm_source.build_response(clean_word, lang)
        else:
            src = _SOURCES[source]
            try:
                result = await get_etymology(word=clean_word, lang_code=lang, source=src)
            except httpx.TimeoutException:
                raise HTTPException(status_code=408, detail="Wikidata query timed out")
            except httpx.HTTPStatusError as e:
                raise HTTPException(status_code=502, detail=f"Wikidata error: {e.response.status_code}")

        if result is None:
            raise HTTPException(
                status_code=404,
                detail=f"No etymology found for '{word}' in language '{lang}'",
            )

        # Store in cache
        if cache:
            try:
                await cache.store(clean_word, lang, source, result)
                log.info("cached: %s [%s/%s]", clean_word, lang, source)
            except Exception:
                log.warning("graph cache write failed", exc_info=True)

    # Trigger background expansion — runs on cache hit AND miss, so a word
    # expanded under older logic re-expands once should_expand detects it.
    # Gated by enable_expansion (set False during Phases 1–3 while cache model migrates).
    if settings.enable_expansion and cache and source != "llm":
        translator = _get_translator(request)
        if translator:
            try:
                should = await cache.should_expand(clean_word, lang, source)
                if should:
                    from app.services.expansion import expand_word
                    task = asyncio.create_task(
                        expand_word(clean_word, lang, source, cache, translator, settings.expand_langs)
                    )
                    _background_tasks.add(task)
                    task.add_done_callback(_background_tasks.discard)
                    log.info("expansion triggered: %s [%s/%s]", clean_word, lang, source)
            except Exception:
                log.warning("failed to trigger expansion", exc_info=True)

    # Record the user-initiated search for the "recently explored" feed.
    # Kept outside the enable_expansion gate so /recent still works when expansion
    # is disabled during Phases 1–3.
    if cache and source != "llm":
        try:
            await cache.record_search(clean_word, lang, source)
        except Exception:
            log.warning("failed to record recent search", exc_info=True)

    return result


@router.get("/etymology/v2", response_model=GraphResponse)
@limiter.limit(
    _rate_limit_for_source,
    key_func=_rate_limit_key,
    error_message="Rate limit exceeded. Please try again shortly.",
)
async def etymology_v2(
    request: Request,
    word: str = Query(..., min_length=1, max_length=100),
    lang: str = Query(default="en", min_length=2, max_length=10),
    source: str = Query(default="combined", pattern="^(combined|wikidata|wiktionary)$"),
) -> GraphResponse:
    clean_word = word.strip()
    src = _SOURCES[source]
    try:
        raw = await src.fetch_edges(clean_word, lang)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Source error: {exc}") from exc

    if not raw.edges:
        raise HTTPException(
            status_code=404,
            detail=f"No etymology found for '{word}' in language '{lang}'",
        )

    cache = get_graph_cache(request)
    if cache:
        root = graph_builder.project_tree(raw)
        if root:
            try:
                if await cache.get(clean_word, lang, source) is None:
                    await cache.store(
                        clean_word,
                        lang,
                        source,
                        EtymologyResponse(
                            word=clean_word,
                            root=root,
                            node_count=tree_builder.count_nodes(root),
                        ),
                    )
            except Exception:
                log.warning("failed to store v2 tree projection", exc_info=True)

        try:
            await cache.record_search(clean_word, lang, source)
        except Exception:
            log.warning("failed to record recent search for v2", exc_info=True)

        if settings.enable_expansion:
            translator = _get_translator(request)
            if translator:
                try:
                    should = await cache.should_expand(clean_word, lang, source)
                    if should:
                        from app.services.expansion import expand_word
                        task = asyncio.create_task(
                            expand_word(clean_word, lang, source, cache, translator, settings.expand_langs)
                        )
                        _background_tasks.add(task)
                        task.add_done_callback(_background_tasks.discard)
                        log.info("v2 expansion triggered: %s [%s/%s]", clean_word, lang, source)
                except Exception:
                    log.warning("failed to trigger v2 expansion", exc_info=True)

    return graph_builder.build_graph(raw, word=clean_word)


@router.get("/recent", response_model=RecentSearchesResponse)
@limiter.limit("60/minute")
async def recent_searches(
    request: Request,
    limit: int = Query(default=12, ge=1, le=50),
) -> RecentSearchesResponse:
    cache = get_graph_cache(request)
    if not cache:
        return RecentSearchesResponse(searches=[])
    try:
        rows = await cache.get_recent(limit)
    except Exception:
        log.warning("recent searches read failed", exc_info=True)
        return RecentSearchesResponse(searches=[])
    return RecentSearchesResponse(searches=rows)


@router.get("/etymology/family", response_model=FamilyResponse)
@limiter.limit(settings.rate_limit_api)
async def etymology_family(
    request: Request,
    word: str = Query(..., min_length=1, max_length=100),
    lang: str = Query(default="en", min_length=2, max_length=10),
    source: str = Query(default="combined", pattern="^(combined|wikidata|wiktionary)$"),
) -> FamilyResponse:
    cache = get_graph_cache(request)
    if not cache:
        raise HTTPException(status_code=503, detail="Graph cache not configured")

    try:
        result = await cache.get_family(word.strip(), lang, source)
    except Exception:
        log.warning("family cache read failed", exc_info=True)
        raise HTTPException(status_code=500, detail="Cache read error")

    if result is None:
        raise HTTPException(status_code=404, detail="No family found")

    return result
