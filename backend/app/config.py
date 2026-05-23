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
    translation_engine: str = "mymemory"
    mymemory_email: str | None = None
    expand_langs: list[str] = ["fr", "de", "es", "it", "pt", "nl", "ru", "ar", "fa", "tr", "ja", "ko", "zh"]


settings = Settings()
