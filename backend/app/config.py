from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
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
    # show each language's own origin tree.
    # Disabled by default: the legacy expansion
    # path writes no-`mode` Query/ConceptGroup nodes and synthetic label nodes,
    # which both pollute the cache and violate the NODE KEY constraints that
    # require `mode`. Set ENABLE_EXPANSION=true to force on.
    enable_expansion: bool = False
    # Graph snapshot versioning.
    # Bumped when the snapshot schema changes. Snapshots below this version are
    # treated as stale and ignored by get_graph / get_family.
    #   v2: snapshots persist IPA / transliteration / gloss / confidence /
    #   edge source / n-ary derivation events, so a cache hit returns the same
    #   data as the originating fetch.
    graph_schema_version: int = 2
    # Dev escape hatch: when True, skip all Neo4j graph-cache reads/writes so
    # polluted v1 data can't leak while building. Set in .env during development.
    bypass_legacy_cache: bool = False

    # ------------------------------------------------------------------
    # Wiktextract / kaikki local ingestion
    # ------------------------------------------------------------------
    # When True the wiktextract source (and combined merge) read from a local
    # indexed sidecar built by `app.scripts.ingest_wiktextract`. When the index
    # is missing the source degrades to empty (never hard-fails the request), so
    # defaulting True is safe: combined gains IPA/translit/gloss
    # wherever the index has data, and a deploy without an index just behaves as
    # before. Set WIKTEXTRACT_ENABLED=false to force off.
    wiktextract_enabled: bool = True
    # On-disk index path. Relative to the backend cwd (dev commands run from
    # `backend/`), so this resolves to `backend/data/wiktextract.sqlite` — NOT
    # `backend/backend/data/...`. The source resolves it against the backend root.
    wiktextract_index_path: str = "data/wiktextract.sqlite"
    # Source-language entries to import (the words users search). The index stays
    # small because we keep only these + the ancestor codes below.
    wiktextract_langs: list[str] = [
        "en", "de", "fr", "es", "it", "pt", "nl", "ru", "ar", "fa",
        "tr", "hi", "he", "sa", "el", "sv", "pl", "uk", "zh", "ja", "ko",
    ]
    # Proto/historical codes that ancestry chains pass THROUGH. Filtering by
    # wiktextract_langs alone would truncate chains (e.g. ملح never reaching
    # Proto-Semitic), so these are imported too.
    wiktextract_required_ancestor_langs: list[str] = [
        # Germanic
        "enm", "ang", "gem-pro", "gmw-pro", "gmh", "goh", "osx", "dum", "non", "got",
        # Italic / Romance
        "la", "la-lat", "la-vul", "la-med", "la-cla", "itc-pro", "fro", "frm", "pro",
        # Hellenic
        "grc",
        # Indo-Iranian / Indo-European
        "ine-pro", "iir-pro", "ira-pro", "sa", "peo", "pal", "xbc",
        # Slavic
        "sla-pro", "orv", "cu",
        # Semitic
        "ar-cls", "sem-pro", "sem-wes-pro", "syc", "arc", "akk", "hbo",
        # Armenian
        "xcl",
    ]
    # Upstream raw combined dump (stream-filtered during ingest). Documented for
    # the refresh command; not fetched at runtime.
    wiktextract_dump_url: str = "https://kaikki.org/dictionary/raw-wiktextract-data.jsonl.gz"
    # Bound the recursive ancestry walk so a cyclic/self-referential entry can't
    # loop forever.
    wiktextract_max_depth: int = 16
    # ------------------------------------------------------------------
    # Supabase / stories / narrator
    # ------------------------------------------------------------------
    supabase_url: str | None = None
    # HS256 shared secret — fallback only; JWKS (RS256) is the default verify path.
    supabase_jwt_secret: str | None = None
    # Secret API key (from Supabase dashboard → API keys → Secret key).
    # Used server-side only for Storage uploads and signed URL generation.
    supabase_secret_key: str | None = None
    # Private Storage bucket name for pre-generated story audio.
    # Must be set explicitly — no default to avoid accidental cross-project collisions.
    supabase_audio_bucket: str | None = None
    # Signed URL TTL in seconds (default: 2 hours).
    supabase_audio_signed_url_ttl: int = 7200
    # Runtime role (app_login) — DML only, transaction pooler (port 6543).
    database_url: str | None = None
    # Migration role (owner) — DDL, session mode (port 5432).
    migration_database_url: str | None = None

    # ------------------------------------------------------------------
    # TTS (text-to-speech for cinematic story playback)
    # ------------------------------------------------------------------
    # Provider identifier — must match a branch in services/tts/__init__.py.
    # Supported now: "openai". Future: "elevenlabs", "azure", "cartesia".
    tts_provider: str = "openai"
    # OpenAI speech generation model. gpt-4o-mini-tts is the current default;
    # tts-1 and tts-1-hd remain available as lower-control legacy choices.
    tts_model: str = "gpt-4o-mini-tts"
    # Voice — OpenAI speech voices include alloy, ash, ballad, coral, echo,
    # fable, nova, onyx, sage, shimmer, and verse.
    tts_voice: str = "nova"
    # Hard cap on input characters per request (prevents abuse / runaway cost).
    # Long enough for a richer beat narration without clipping mid-sentence.
    tts_max_chars: int = 900

    story_model_free: str = "gpt-5.4-mini"
    story_models: list[str] = ["gpt-5.5", "gpt-5.4", "gpt-5.4-mini", "gpt-5.4-nano"]
    free_story_daily_limit: int = 3
    # TTS beats per day for free-tier users (separate counter from stories).
    # ~5–10 beats per story, so 30 ≈ 3–6 story playbacks per day.
    tts_free_daily_limit: int = 30
    story_max_output_tokens: int = 4096
    story_max_payload_nodes: int = 30
    moderation_enabled: bool = True
    comic_text_models: list[str] = ["gpt-5.4-mini", "gpt-5.4"]
    comic_image_models: list[str] = ["gpt-image-2", "gpt-image-1"]
    comic_default_text_model: str = "gpt-5.4-mini"
    comic_default_image_model: str = "gpt-image-2"
    comic_max_panels: int = 4
    comic_max_prompt_chars: int = 1200

    # Translation Atlas: computed on the fly per request. A globally
    # diverse, bounded list (NOT the first-N of expand_langs, which is
    # European-heavy and dropped Farsi/Arabic/Hindi/CJK). Tune to trade breadth
    # for latency.
    atlas_langs: list[str] = [
        # Europe
        "de", "nl", "sv", "fr", "it", "es", "pt", "ru", "pl", "uk", "el", "la",
        # Middle East
        "ar", "fa", "he",
        # South Asia
        "hi",
        # Turkic / East Asia
        "tr", "zh", "ja", "ko",
    ]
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
