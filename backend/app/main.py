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

from app.config import settings
from app.limiter import limiter
from app.routers.etymology import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(title="Etymology Map API", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET"],
    allow_headers=["*"],
)

app.include_router(router)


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
