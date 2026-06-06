# Architecture

How Lexoroute turns a word into an interactive etymology map, and the
conventions to follow when contributing. For setup and scripts, see the
[root README](../README.md) and [CONTRIBUTING.md](../CONTRIBUTING.md).

## Request flow

```
GET /api/etymology?word=X&source=combined
        │
        ▼
  routers/etymology.py          # validates params, picks source
        │
        ▼
  services/sources/combined.py  # runs wikidata + wiktionary concurrently
        │
        ▼
  services/tree_builder.py      # converts flat edge list → nested EtymologyNode tree
        │
        ▼
  JSON response (word, root: EtymologyNode, node_count)
        │
        ▼ (frontend)
  hooks/useEtymology.ts         # TanStack Query, caches by [word, source]
        │
        ▼
  components/EtymologyMap.tsx   # deck.gl layers over MapLibre basemap
```

**Key data-flow note:** coordinates come from `backend/app/data/language_coords.py`
(a static lookup by Wikidata QID), **not** from the etymology APIs. If a
language QID is missing from that dict, its node has no coordinates and won't
appear on the map. This is why adding a language is just a dictionary entry —
see [CONTRIBUTING.md](../CONTRIBUTING.md#adding-a-language).

## Backend conventions

- **Everything is async** — use `httpx.AsyncClient` for outbound HTTP, never `requests`.
- New data sources implement the `EtymologySource` protocol in
  `services/sources/base.py`, then register in `routers/etymology.py`'s `SOURCES` dict.
- Config lives in `app/config.py` (`pydantic-settings`). Add new settings there
  and read them via the settings object — never hardcode URLs or timeouts, and
  mirror any new key into `backend/.env.example`.
- The SPARQL client in `services/sparql.py` has a TTL in-memory cache. Pass
  `cache_ttl=0` in tests to bypass it.

## Frontend conventions

- Server state goes through TanStack Query (`useEtymology`); there is no global
  client store yet (Zustand is installed but unused).
- Map layers are defined inline in `EtymologyMap.tsx`. Keep them there unless
  there are more than ~8 layers.
- The `MapView` instance is memoized (`useMemo(() => new MapView(...), [])`).
  Don't move it outside the component or pass a new instance per render —
  deck.gl re-initialises its view on reference change.
- `overflow: hidden` on `html` / `body` / `#root` is intentional — it prevents
  scrollbar thrash on high-DPI displays.
- Great-circle paths use 33 interpolation points; arrow markers sit at the 2/3
  mark of the path (`path[Math.round(path.length * 2/3)]`).

## Data sources

- **Wikidata SPARQL** — queries lexeme entities via the `P5191` (derived from)
  property, walking up to 10 ancestor hops. Good coverage for English, French,
  German, Spanish.
- **Wiktionary** — parses etymology sections, extracting `{{inh}}`, `{{der}}`,
  and `{{bor}}` templates. 40+ language codes including historical forms.
- **Combined** — runs both concurrently, merges by normalising lemmas, dedupes.
- **AI (LLM)** — OpenAI structured output constrained to the known language set.
  Input is sanitised and capped at 50 characters. Requires `OPENAI_API_KEY`.

## Known constraints

- Wikidata SPARQL has a public rate limit (~60 req/min); the in-memory cache
  (`CACHE_TTL`, default 3600s) mitigates this. `SPARQL_TIMEOUT` defaults to 55s,
  just under Wikidata's 60s server-side limit.
- Wikidata only has structured etymology for a subset of languages; Wiktionary
  tends to have better historical chains.
- The combined source merges by normalising lemmas, so words with identical
  forms in different languages can incorrectly deduplicate.
- Python 3.14 is required (`backend/.python-version`, `pyproject.toml`).
