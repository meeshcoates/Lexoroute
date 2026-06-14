from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    cors_origins: list[str] = ["http://localhost:5173"]
    sparql_endpoint: str = "https://query.wikidata.org/sparql"
    sparql_timeout: float = 55.0
    cache_ttl: int = 3600
    openai_api_key: str | None = None
    openai_model: str = "gpt-5.5"
    neo4j_uri: str | None = None
    neo4j_username: str = "neo4j"
    neo4j_password: str | None = None
    neo4j_database: str = "neo4j"
    wikimedia_user_agent: str = "Lexoroute/0.1 (https://lexoroute-latest.onrender.com)"
    rate_limit_ai: str = "5/minute"
    rate_limit_api: str = "30/minute"
    translation_engine: str = "wikidata"
    mymemory_email: str | None = None
    # Atlas expansion: translate the searched word into configured languages and
    # show each language's own origin tree. Set ENABLE_EXPANSION=false to disable.
    enable_expansion: bool = True
    # Atlas mode: show the word in every language with its own origin tree, not
    # just genetic cognates — so non-IE languages are intentionally included.
    # Regionally diverse: Europe, Middle East, South Asia, Africa, East Asia.
    expand_langs: list[str] = [
        # Germanic
        "de", "nl", "sv", "da", "nb",
        # Romance / Southern Europe
        "fr", "it", "es", "pt", "ro", "ca",
        # Slavic
        "ru", "pl", "uk", "cs",
        # Other European
        "el", "fi", "hu", "tr",
        # Middle East
        "ar", "he", "fa",
        # South Asia
        "hi", "bn",
        # Africa
        "sw", "ha", "am", "yo", "zu",
        # East Asia
        "zh", "ko", "ja",
    ]


settings = Settings()
