from app.services.translation.base import TranslationEngine
from app.services.translation.mymemory import MyMemoryEngine


def get_translator(engine: str = "wikidata", **kwargs) -> TranslationEngine:
    if engine == "mymemory":
        return MyMemoryEngine(**kwargs)
    if engine == "wiktionary":
        from app.services.translation.wiktionary_trans import WiktionaryTranslationEngine
        return WiktionaryTranslationEngine()
    if engine == "wikidata":
        from app.services.translation.wikidata_concept import WikidataConceptTranslator
        return WikidataConceptTranslator()
    raise ValueError(f"Unknown translation engine: {engine!r}")
