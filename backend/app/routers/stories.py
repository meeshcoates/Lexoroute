"""Stories router — Phase 2: generation endpoint + feedback."""

import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
import httpx
from slowapi.util import get_remote_address
from sqlalchemy import delete, select, text

from app.auth import AuthUser, claims_json, optional_user, require_user, verify_access_token
from app.config import settings
from app.limiter import limiter
from app.models.db_models import Feedback, Profile, Story
from app.models.stories import (
    FeedbackCreate,
    FeedbackResponse,
    ProfileResponse,
    ProfileUpdate,
    StoryCreate,
    StoryListItem,
    StoryOptionsResponse,
    StoryOwner,
    StoryPublic,
    StoryUpdate,
)
from app.services import graph_builder
from app.services.db import authenticated_session, public_session, reserve_daily_cap
from app.services.sources.combined import CombinedSource
from app.services.sources.wikidata import WikidataSource
from app.services.sources.wiktextract import WiktextractSource
from app.services.sources.wiktionary import WiktionarySource
from app.services.story_narrator import build_payload, moderate, narrate

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api")

_STORY_SOURCES = {
    "combined": CombinedSource(),
    "wikidata": WikidataSource(),
    "wiktionary": WiktionarySource(),
    "wiktextract": WiktextractSource(),
}

_EFFORT_LEVELS = ("none", "low", "medium", "high", "xhigh")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _story_rate_limit_key(request: Request) -> str:
    auth = request.headers.get("authorization", "")
    scheme, _, token = auth.partition(" ")
    if scheme.lower() == "bearer" and token:
        try:
            return f"user:{verify_access_token(token).user_id}"
        except HTTPException:
            pass
    return f"ip:{get_remote_address(request)}"


def _validated_pref_model(value: str | None) -> str | None:
    if value in (None, ""):
        return None
    if value not in settings.story_models:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Model is not available for story generation",
        )
    return value


def _validated_pref_effort(value: str | None) -> str | None:
    if value in (None, ""):
        return None
    if value not in _EFFORT_LEVELS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reasoning effort must be none, low, medium, high, or xhigh",
        )
    return value


def _resolve_generation_options(tier: str, profile: Profile | None) -> tuple[str, str | None]:
    if tier == "free":
        return settings.story_model_free, "low"

    pref_model = _validated_pref_model(profile.pref_model if profile else None)
    pref_effort = _validated_pref_effort(profile.pref_effort if profile else None)
    return pref_model or settings.story_model_free, pref_effort or "medium"


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------

@router.get("/story-options", response_model=StoryOptionsResponse)
async def get_story_options() -> StoryOptionsResponse:
    return StoryOptionsResponse(
        story_model_free=settings.story_model_free,
        story_models=settings.story_models,
        effort_levels=list(_EFFORT_LEVELS),
    )


@router.get("/profile/me", response_model=ProfileResponse)
async def get_my_profile(
    user: Annotated[AuthUser, Depends(require_user)],
) -> ProfileResponse:
    async with authenticated_session(user.user_id, claims_json(user)) as session:
        row = await session.get(Profile, uuid.UUID(user.user_id))
        if row is None:
            row = Profile(user_id=uuid.UUID(user.user_id))
            session.add(row)
            await session.flush()
        return ProfileResponse.model_validate(row)


@router.patch("/profile/me", response_model=ProfileResponse)
async def update_my_profile(
    body: ProfileUpdate,
    user: Annotated[AuthUser, Depends(require_user)],
) -> ProfileResponse:
    async with authenticated_session(user.user_id, claims_json(user)) as session:
        row = await session.get(Profile, uuid.UUID(user.user_id))
        if row is None:
            row = Profile(user_id=uuid.UUID(user.user_id))
            session.add(row)
        fields = body.model_fields_set
        if "display_name" in fields:
            row.display_name = body.display_name
        if "pref_model" in fields:
            row.pref_model = _validated_pref_model(body.pref_model)
        if "pref_effort" in fields:
            row.pref_effort = _validated_pref_effort(body.pref_effort)
        await session.flush()
        return ProfileResponse.model_validate(row)


# Columns granted to app_public — must match bootstrap.sql column-level GRANT.
# Using explicit selects avoids a "permission denied for table stories" from SELECT *.
_PUBLIC_COLS = (
    Story.id, Story.word, Story.lang, Story.source,
    Story.title, Story.beats, Story.prose, Story.created_at,
)


# ---------------------------------------------------------------------------
# Gallery (public, anonymous)
# ---------------------------------------------------------------------------

@router.get("/gallery", response_model=list[StoryPublic])
async def get_gallery(
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
) -> list[StoryPublic]:
    async with public_session() as session:
        result = await session.execute(
            select(*_PUBLIC_COLS)
            # RLS policy stories_public_read already enforces is_public=true AND
            # moderation_status='approved'. Don't reference those columns here —
            # app_public has column-level SELECT only on _PUBLIC_COLS; putting
            # ungrantd columns in WHERE causes "permission denied for table stories".
            .order_by(Story.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        rows = result.mappings().all()
        return [StoryPublic.model_validate(dict(r)) for r in rows]


# ---------------------------------------------------------------------------
# Story generation (authenticated, rate-limited)
# ---------------------------------------------------------------------------

@router.post("/stories", response_model=StoryOwner, status_code=status.HTTP_201_CREATED)
@limiter.limit(
    settings.rate_limit_ai,
    key_func=_story_rate_limit_key,
    error_message="Too many story requests. Please try again shortly.",
)
async def create_story(
    request: Request,
    body: StoryCreate,
    user: Annotated[AuthUser, Depends(require_user)],
    x_openai_key: str | None = Header(default=None),
) -> StoryOwner:
    uid = uuid.UUID(user.user_id)
    tier = "byo" if x_openai_key else "free"

    # --- Tier constraints ---
    if tier == "free":
        if body.tone_note:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="tone_note is only available for BYO key users",
            )
        if body.publish:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Free tier stories are published automatically after moderation review",
            )
        if not settings.openai_api_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Story generation not available (server key not configured)",
            )
        api_key: str = settings.openai_api_key
        model, effort = _resolve_generation_options(tier, None)
    else:
        api_key = x_openai_key  # type: ignore[assignment]
        # Resolve model from profile; validate against server allow-list at call time
        # so a free user can't set an expensive model and spend our key.
        async with authenticated_session(user.user_id, claims_json(user)) as _s:
            profile = await _s.get(Profile, uid)
        model, effort = _resolve_generation_options(tier, profile)

    # --- Fetch v2 graph (before touching the daily cap) ---
    src = _STORY_SOURCES[body.source]
    clean_word = body.word.strip()
    try:
        raw = await src.fetch_edges(clean_word, body.lang, body.sense)
    except httpx.TimeoutException:
        raise HTTPException(status_code=status.HTTP_408_REQUEST_TIMEOUT, detail="Etymology source timed out")
    except Exception as exc:
        log.warning("etymology fetch error for story", exc_info=True)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Etymology source error: {exc}") from exc

    if not raw.edges:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No etymology found for '{body.word}' in language '{body.lang}'",
        )

    graph = graph_builder.build_graph(raw, word=clean_word)
    steps = build_payload(graph, sense=body.sense)

    if not steps:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Etymology chain too short to narrate")

    # --- Reserve daily cap (free only) — atomic, before any model call ---
    if tier == "free":
        async with authenticated_session(user.user_id, claims_json(user)) as _s:
            await reserve_daily_cap(_s, uid, settings.free_story_daily_limit, kind="story")

    # --- Moderate tone_note before generation (BYO only) ---
    if body.tone_note:
        if not await moderate([body.tone_note]):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Tone note failed content moderation",
            )

    # --- Narrate (outside DB — may take 10–30 s) ---
    try:
        result = await narrate(
            steps,
            api_key=api_key,
            model=model,
            effort=effort,
            tone_note=body.tone_note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    except Exception as exc:
        log.warning("narrate failed", exc_info=True)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Story generation failed: {exc}") from exc

    prose = "\n\n".join(b["text"] for b in result.beats)

    # --- Moderate prose + determine visibility ---
    # free OR publish=True → moderate inline; fail-closed → not approved
    # BYO private              → persist as pending; moderate on Publish
    if tier == "free" or body.publish:
        mod_passed = await moderate([prose])
        is_public = mod_passed
        moderation_status = "approved" if mod_passed else "pending"
    else:
        is_public = False
        moderation_status = "pending"

    # --- Persist story ---
    story = Story(
        owner_id=uid,
        word=clean_word,
        lang=body.lang,
        source=body.source,
        sense=body.sense,
        tier=tier,
        model=model,
        payload=graph.model_dump(mode="json"),
        beats=result.beats,
        prose=prose,
        title=result.title,
        is_public=is_public,
        moderation_status=moderation_status,
    )
    async with authenticated_session(user.user_id, claims_json(user)) as _s:
        _s.add(story)
        await _s.flush()
        return StoryOwner.model_validate(story)


# ---------------------------------------------------------------------------
# My stories (authenticated)
# ---------------------------------------------------------------------------

@router.get("/stories/me", response_model=list[StoryListItem])
async def get_my_stories(
    user: Annotated[AuthUser, Depends(require_user)],
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
) -> list[StoryListItem]:
    async with authenticated_session(user.user_id, claims_json(user)) as session:
        result = await session.execute(
            select(Story)
            .where(Story.owner_id == uuid.UUID(user.user_id))
            .order_by(Story.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        rows = result.scalars().all()
        return [StoryListItem.model_validate(r) for r in rows]


@router.get("/stories/{story_id}", response_model=StoryOwner | StoryPublic)
async def get_story(
    story_id: uuid.UUID,
    user: Annotated[AuthUser | None, Depends(optional_user)],
) -> StoryOwner | StoryPublic:
    if user:
        async with authenticated_session(user.user_id, claims_json(user)) as session:
            row = await session.get(Story, story_id)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Story not found")
        if str(row.owner_id) == user.user_id:
            return StoryOwner.model_validate(row)
        return StoryPublic.model_validate(row)
    else:
        # Anonymous: select only the columns app_public has been granted.
        async with public_session() as session:
            result = await session.execute(
                select(*_PUBLIC_COLS).where(Story.id == story_id)
            )
            row_map = result.mappings().one_or_none()
        if row_map is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Story not found")
        return StoryPublic.model_validate(dict(row_map))


@router.patch("/stories/{story_id}", response_model=StoryOwner)
async def update_story(
    story_id: uuid.UUID,
    body: StoryUpdate,
    user: Annotated[AuthUser, Depends(require_user)],
) -> StoryOwner:
    # Step 1: read the row (short transaction — no long waits inside).
    async with authenticated_session(user.user_id, claims_json(user)) as session:
        row = await session.get(Story, story_id)
        if row is None or row.owner_id != uuid.UUID(user.user_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Story not found")
        if row.tier == "free" and not body.is_public:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Free-tier stories cannot be made private",
            )
        prose_snapshot = row.prose

    # Step 2: re-run moderation outside the transaction (potentially slow).
    new_moderation_status: str | None = None
    if body.is_public:
        if not prose_snapshot:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Story has no content to publish",
            )
        if not await moderate([prose_snapshot]):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Story failed content moderation and cannot be published",
            )
        new_moderation_status = "approved"

    # Step 3: apply the update.
    async with authenticated_session(user.user_id, claims_json(user)) as session:
        row = await session.get(Story, story_id)
        if row is None or row.owner_id != uuid.UUID(user.user_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Story not found")
        row.is_public = body.is_public
        if new_moderation_status is not None:
            row.moderation_status = new_moderation_status
        await session.flush()
        # `updated_at` is database-generated on UPDATE; refresh before Pydantic
        # serialization so async SQLAlchemy does not try a lazy load later.
        await session.refresh(row)
        return StoryOwner.model_validate(row)


@router.delete("/stories/{story_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_story(
    story_id: uuid.UUID,
    user: Annotated[AuthUser, Depends(require_user)],
) -> None:
    async with authenticated_session(user.user_id, claims_json(user)) as session:
        result = await session.execute(
            delete(Story).where(
                Story.id == story_id,
                Story.owner_id == uuid.UUID(user.user_id),
            )
        )
        if result.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Story not found")


# ---------------------------------------------------------------------------
# Feedback
# ---------------------------------------------------------------------------

@router.post(
    "/stories/{story_id}/feedback",
    response_model=FeedbackResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_feedback(
    story_id: uuid.UUID,
    body: FeedbackCreate,
    user: Annotated[AuthUser, Depends(require_user)],
) -> FeedbackResponse:
    async with authenticated_session(user.user_id, claims_json(user)) as session:
        fb = Feedback(
            story_id=story_id,
            user_id=uuid.UUID(user.user_id),
            kind=body.kind,
            note=body.note,
        )
        session.add(fb)
        await session.flush()
        return FeedbackResponse.model_validate(fb)
