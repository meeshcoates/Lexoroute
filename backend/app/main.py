import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

from app.config import settings
from app.limiter import limiter
from app.routers.etymology import router as etymology_router
from app.routers.stories import router as stories_router
from app.routers.tts import router as tts_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Database — build engine and run fail-closed security guard.
    if settings.database_url:
        from app.services.db import _build_engine, verify_db_security
        _build_engine()
        await verify_db_security()

    if settings.neo4j_uri and settings.neo4j_password:
        from app.services.graph_cache import GraphCache
        cache = GraphCache(settings.neo4j_uri, settings.neo4j_username, settings.neo4j_password, settings.neo4j_database)
        try:
            await cache.init_constraints()
            app.state.graph_cache = cache
            log.info("Neo4j graph cache connected")
        except Exception:
            log.warning("Neo4j unavailable — graph cache disabled", exc_info=True)

    from app.services.translation import get_translator
    kwargs = {}
    if settings.mymemory_email:
        kwargs["email"] = settings.mymemory_email
    app.state.translator = get_translator(settings.translation_engine, **kwargs)
    log.info("Translation engine: %s", settings.translation_engine)

    yield

    if hasattr(app.state, "graph_cache"):
        await app.state.graph_cache.close()
    if hasattr(app.state, "translator"):
        await app.state.translator.close()


app = FastAPI(title="Etymology Map API", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["*"],
)

app.include_router(etymology_router)
app.include_router(stories_router)
app.include_router(tts_router)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


static_dir = Path(__file__).resolve().parent.parent / "static"

if static_dir.exists():
    app.mount(
        "/assets",
        StaticFiles(directory=static_dir / "assets"),
        name="assets",
    )

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str) -> Response:
        requested_file = static_dir / full_path
        if full_path and requested_file.is_file():
            return FileResponse(requested_file)
        return FileResponse(
            static_dir / "index.html",
            headers={"Cache-Control": "no-store"},
        )
else:

    @app.get("/", include_in_schema=False)
    async def api_root() -> dict[str, str]:
        return {"service": "Etymology Map API"}
