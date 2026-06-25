"""Supabase Storage helpers for pre-generated story audio.

Uses the Supabase Storage REST API directly via httpx — no supabase-py dependency.
All operations require SUPABASE_SECRET_KEY and SUPABASE_AUDIO_BUCKET to be set.
When either is missing the helpers are no-ops (audio pre-gen silently skipped).
"""
from __future__ import annotations

import logging

import httpx

from app.config import settings

log = logging.getLogger(__name__)

# Supabase Storage REST API docs:
# https://supabase.com/docs/reference/javascript/storage-from-upload
# Batch sign endpoint: POST /storage/v1/object/sign/{bucket}
#   body: { paths: [...], expiresIn: <seconds> }


def _storage_base() -> str | None:
    if not settings.supabase_url:
        return None
    return f"{settings.supabase_url.rstrip('/')}/storage/v1"


def _auth_headers() -> dict[str, str] | None:
    if not settings.supabase_secret_key:
        return None
    return {
        "Authorization": f"Bearer {settings.supabase_secret_key}",
        "apikey": settings.supabase_secret_key,
    }


def _storage_ready() -> bool:
    return bool(
        settings.supabase_url
        and settings.supabase_secret_key
        and settings.supabase_audio_bucket
    )


async def upload_audio(path: str, audio_bytes: bytes, content_type: str = "audio/mpeg") -> bool:
    """Upload audio bytes to the private bucket at *path*.

    Returns True on success, False on any error (caller treats audio as optional).
    *path* should be unique per beat, e.g. "stories/{story_id}/{beat_index}.mp3".
    """
    if not _storage_ready():
        return False

    base = _storage_base()
    headers = _auth_headers()
    bucket = settings.supabase_audio_bucket
    url = f"{base}/object/{bucket}/{path}"

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                url,
                content=audio_bytes,
                headers={
                    **headers,  # type: ignore[arg-type]
                    "Content-Type": content_type,
                    "x-upsert": "true",  # idempotent re-uploads
                },
            )
            if resp.status_code not in (200, 201):
                log.warning("Storage upload failed: %s %s", resp.status_code, resp.text[:200])
                return False
            return True
    except Exception:
        log.warning("Storage upload error for path %s", path, exc_info=True)
        return False


async def sign_paths(paths: list[str]) -> dict[str, str]:
    """Return {path: signed_url} for each path that signs successfully.

    Uses Supabase's batch sign endpoint — one round-trip for N paths.
    Missing or failed paths are omitted from the result (caller falls back
    to on-demand TTS for those beats).
    """
    if not _storage_ready() or not paths:
        return {}

    base = _storage_base()
    headers = _auth_headers()
    bucket = settings.supabase_audio_bucket
    url = f"{base}/object/sign/{bucket}"

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                url,
                json={"paths": paths, "expiresIn": settings.supabase_audio_signed_url_ttl},
                headers={**headers, "Content-Type": "application/json"},  # type: ignore[arg-type]
            )
            if resp.status_code != 200:
                log.warning("Batch sign failed: %s %s", resp.status_code, resp.text[:200])
                return {}

            result: dict[str, str] = {}
            supabase_url = settings.supabase_url.rstrip("/")  # type: ignore[union-attr]
            for item in resp.json():
                # Each item: {"path": "...", "signedURL": "/storage/v1/object/sign/...?token=..."}
                path = item.get("path") or item.get("key")
                signed = item.get("signedURL") or item.get("signedUrl")
                if path and signed:
                    # signedURL may be relative — make it absolute
                    if signed.startswith("/"):
                        signed = f"{supabase_url}{signed}"
                    result[path] = signed
            return result
    except Exception:
        log.warning("Batch sign error", exc_info=True)
        return {}


async def prepare_beat_audio_urls(beats: list[dict]) -> list[dict]:
    """Replace audio_path → audio_url in every beat using a single batch sign call.

    Beats that have no audio_path, or whose path fails to sign, keep audio_url=None
    so StoryPlayer falls back to on-demand TTS.

    Returns a NEW list (beats are dicts — mutated copies).
    """
    if not _storage_ready():
        return beats

    paths = [b["audio_path"] for b in beats if b.get("audio_path")]
    if not paths:
        return beats

    signed = await sign_paths(paths)

    result = []
    for b in beats:
        beat = dict(b)
        path = beat.get("audio_path")
        if path and path in signed:
            beat["audio_url"] = signed[path]
        result.append(beat)
    return result
