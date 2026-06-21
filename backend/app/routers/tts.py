from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel

from app.auth import AuthUser, optional_user, claims_json
from app.config import settings
from app.limiter import limiter

router = APIRouter()


class TTSRequest(BaseModel):
    text: str


def _clip_for_tts(value: str) -> str:
    text = value.strip()
    if len(text) <= settings.tts_max_chars:
        return text

    clipped = text[: settings.tts_max_chars].rstrip()
    sentence_end = max(clipped.rfind("."), clipped.rfind("!"), clipped.rfind("?"))
    if sentence_end >= int(settings.tts_max_chars * 0.55):
        return clipped[: sentence_end + 1].strip()
    return clipped.rstrip(",;: -") + "."


@router.post("/api/tts")
@limiter.limit("20/minute")
async def synthesize_speech(
    body: TTSRequest,
    request: Request,
    user: Annotated[AuthUser | None, Depends(optional_user)],
    x_tts_key: str | None = Header(None, alias="X-TTS-Key"),
) -> Response:
    """Synthesize *text* to MP3 via the configured TTS provider.

    Free-tier (authenticated, no BYO key): each call counts toward the daily
    TTS quota (``tts_free_daily_limit``). BYO-key callers pay their own API
    costs so are not counted. Anonymous callers are IP rate-limited only.

    The optional ``X-TTS-Key`` header is provider-agnostic: today it forwards
    to OpenAI; future providers (ElevenLabs etc.) use the same header, routed
    by the backend factory.

    Returns ``audio/mpeg`` bytes ready to play in the browser.
    """
    text = _clip_for_tts(body.text)
    if not text:
        raise HTTPException(status_code=400, detail="text must not be empty")

    # Free-tier cap: authenticated users with no BYO key spend our API key,
    # so we count each beat against the daily TTS limit.
    is_byo = bool(x_tts_key)
    if user and not is_byo and settings.database_url:
        from app.services.db import authenticated_session, reserve_daily_cap

        async with authenticated_session(str(user.user_id), claims_json(user)) as session:
            await reserve_daily_cap(
                session,
                user.user_id,
                settings.tts_free_daily_limit,
                kind="tts",
            )

    try:
        from app.services.tts import get_tts_provider

        provider = get_tts_provider()
        audio_bytes = await provider.synthesize(text, api_key=x_tts_key or None)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="TTS service unavailable") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="TTS provider error") from exc

    return Response(
        content=audio_bytes,
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store"},
    )
