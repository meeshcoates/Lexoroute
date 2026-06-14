import asyncio
import logging

from fastapi import APIRouter, HTTPException, Query, Request
import httpx
from slowapi.util import get_remote_address

from app.config import settings
from app.limiter import limiter
from app.models.etymology import (
    EtymologyResponse,
    FamilyResponse,
    GraphResponse,
    RecentSearchesResponse,
    SensesResponse,
)
from app.services.atlas import build_atlas
from app.services.etymology_service import get_etymology
from app.services import graph_builder
from app.services.graph_cache import get_graph_cache
from app.services.sources.combined import CombinedSource
from app.services.sources.base import EtymologySource
from app.services.sources.wikidata import WikidataSource
from app.services.sources.wiktextract import WiktextractSource
from app.services.sources.wiktionary import WiktionarySource

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api")

# Single Wiktextract source instance — shared by the trace endpoints (via
# _SOURCES) and the /senses picker endpoint, so they read one index handle.
_wiktextract = WiktextractSource()

_SOURCES: dict[str, EtymologySource] = {
    "combined": CombinedSource(),
    "wikidata": WikidataSource(),
    "wiktionary": WiktionarySource(),
    "wiktextract": _wiktextract,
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
    source: str = Query(default="combined", pattern="^(combined|wikidata|wiktionary|wiktextract|llm)$"),
) -> EtymologyResponse:
    if source == "llm" and len(word.strip()) > 50:
        raise HTTPException(status_code=422, detail="Word must be 50 characters or fewer for AI lookup")

    clean_word = word.strip()
    cache = get_graph_cache(request)

    # Phase 3: the legacy Neo4j tree cache (HAS_ROOT / DERIVED_FROM and mode-less
    # Query writes) is retired. It predates the v2 mode-keyed schema, and its
    # writes now violate the `query_unique_v2` NODE KEY (mode missing) → silent
    # failures. Non-LLM sources are served by the v2 graph endpoint; v1 remains
    # only for the LLM tree+story shape and external callers, and no longer reads
    # or writes the tree cache — it just records the search for /recent.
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

    # Record the user-initiated search for the "recently explored" feed using the
    # mode-keyed v2 Query node (schema-consistent; /recent excludes llm anyway).
    if cache and source != "llm":
        try:
            await cache.record_search_v2(clean_word, lang, source)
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
    source: str = Query(default="combined", pattern="^(combined|wikidata|wiktionary|wiktextract)$"),
    sense: str | None = Query(default=None, max_length=20),
) -> GraphResponse:
    clean_word = word.strip()
    cache = get_graph_cache(request)
    graph: GraphResponse | None = None

    # Phase 4: a sense-specific trace (?sense=) bypasses the cache. The query
    # snapshot is keyed by (word, lang, source, mode) with no sense dimension yet,
    # so caching distinct senses under one key would cross-pollute. Fetch fresh
    # instead; full sense-keyed caching arrives with sense-based identity.
    use_cache = cache is not None and sense is None

    # Phase-2: serve from the query-scoped snapshot on a hit.
    # The v2 endpoint NEVER reads the old tree cache (avoid serving polluted data).
    if use_cache:
        try:
            graph = await cache.get_graph(clean_word, lang, source)
            if graph:
                log.info("v2 cache hit: %s [%s/%s]", clean_word, lang, source)
        except Exception:
            log.warning("v2 graph cache read failed", exc_info=True)

    # Cache miss → fetch fresh from the source and persist the snapshot.
    if graph is None:
        src = _SOURCES[source]
        try:
            raw = await src.fetch_edges(clean_word, lang, sense)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Source error: {exc}") from exc

        if not raw.edges:
            raise HTTPException(
                status_code=404,
                detail=f"No etymology found for '{word}' in language '{lang}'",
            )

        graph = graph_builder.build_graph(raw, word=clean_word)

        if use_cache:
            try:
                await cache.store_graph(clean_word, lang, source, graph)
                log.info("v2 snapshot stored: %s [%s/%s]", clean_word, lang, source)
            except Exception:
                log.warning("failed to store v2 graph snapshot", exc_info=True)

    # Side effects that must fire on BOTH cache hit and miss (mirrors v1):
    #   - record the search so /recent stays correct even when served from cache
    #   - re-trigger expansion when should_expand flags stale logic
    #     (gated by enable_expansion — off during Phases 1–3 per roadmap 1e)
    if cache:
        try:
            await cache.record_search_v2(clean_word, lang, source)
        except Exception:
            log.warning("failed to record v2 recent search", exc_info=True)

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

    return graph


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
    source: str = Query(default="combined", pattern="^(combined|wikidata|wiktionary|wiktextract)$"),
) -> FamilyResponse:
    # Phase 4: the Translation Atlas is computed on the fly (translate → trace
    # each language), not read from the legacy ConceptGroup cache. Returns 200
    # with a (possibly empty) atlas; never 404, so the frontend doesn't retry.
    translator = _get_translator(request)
    if translator is None:
        raise HTTPException(status_code=503, detail="Translation engine not configured")

    src = _SOURCES[source]
    target_langs = settings.expand_langs[: settings.atlas_max_langs]
    try:
        return await build_atlas(word.strip(), lang, src, translator, target_langs)
    except Exception as exc:
        log.warning("atlas build failed", exc_info=True)
        raise HTTPException(status_code=502, detail=f"Atlas error: {exc}") from exc


@router.get("/senses", response_model=SensesResponse)
@limiter.limit(settings.rate_limit_api)
async def senses(
    request: Request,
    word: str = Query(..., min_length=1, max_length=100),
    lang: str = Query(default="en", min_length=2, max_length=10),
) -> SensesResponse:
    """Phase 4: sense candidates for the interactive disambiguation picker.

    Sourced from the Wiktextract index. Returns an empty list (200, not 404) when
    the word has no index entry, so the frontend can proceed to trace silently —
    the picker only appears when ≥2 etymology groups exist.
    """
    clean_word = word.strip()
    candidates = await _wiktextract.list_senses(clean_word, lang)
    return SensesResponse(word=clean_word, lang=lang, senses=candidates)
