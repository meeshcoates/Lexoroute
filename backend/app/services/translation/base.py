from __future__ import annotations

from abc import ABC, abstractmethod


class TranslationEngine(ABC):
    @abstractmethod
    async def translate(self, word: str, source_lang: str, target_lang: str) -> str | None:
        """Return the translated word, or None if unavailable."""
        ...

    async def translate_bulk(
        self, word: str, source_lang: str, target_langs: list[str]
    ) -> dict[str, list[str]]:
        """Return {lang: [candidate, ...]} for each target language.
        Engines should override this for efficiency; default calls translate() per lang."""
        result: dict[str, list[str]] = {}
        for lang in target_langs:
            t = await self.translate(word, source_lang, lang)
            if t:
                result[lang] = [t]
        return result

    async def close(self) -> None:
        pass
