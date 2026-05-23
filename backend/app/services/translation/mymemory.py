from __future__ import annotations

import logging

import httpx

from app.services.translation.base import TranslationEngine

log = logging.getLogger(__name__)

_BASE = "https://api.mymemory.translated.net/get"


class MyMemoryEngine(TranslationEngine):
    """Free translation via MyMemory (10K words/day; 50K with email)."""

    def __init__(self, email: str | None = None) -> None:
        self._extra: dict[str, str] = {"de": email} if email else {}
        self._client = httpx.AsyncClient(timeout=10.0)

    async def translate(self, word: str, source_lang: str, target_lang: str) -> str | None:
        try:
            resp = await self._client.get(
                _BASE,
                params={**self._extra, "q": word, "langpair": f"{source_lang}|{target_lang}"},
            )
            resp.raise_for_status()
            data = resp.json()
            if data.get("responseStatus") == 200:
                text: str = data["responseData"]["translatedText"]
                cleaned = text.lower().strip()
                return cleaned if cleaned else None
        except Exception:
            log.debug("MyMemory translation failed: %s → %s", word, target_lang, exc_info=True)
        return None

    async def close(self) -> None:
        await self._client.aclose()
