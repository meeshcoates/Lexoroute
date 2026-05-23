from app.services.translation.base import TranslationEngine
from app.services.translation.mymemory import MyMemoryEngine


def get_translator(engine: str = "mymemory", **kwargs) -> TranslationEngine:
    if engine == "mymemory":
        return MyMemoryEngine(**kwargs)
    raise ValueError(f"Unknown translation engine: {engine!r}")
