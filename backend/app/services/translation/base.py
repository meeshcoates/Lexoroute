from __future__ import annotations

from abc import ABC, abstractmethod


class TranslationEngine(ABC):
    @abstractmethod
    async def translate(self, word: str, source_lang: str, target_lang: str) -> str | None:
        """Return the translated word, or None if unavailable."""
        ...

    async def close(self) -> None:
        pass
