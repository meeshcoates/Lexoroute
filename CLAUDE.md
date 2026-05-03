# CLAUDE.md — Lexoroute

## Running the project

**Backend** (Python 3.14, FastAPI, uv)
```bash
cd backend
uv run fastapi dev app/main.py   # dev server with reload on :8000
```

**Frontend** (TypeScript, React 19, Vite)
```bash
cd frontend
npm run dev     # :5173, proxies /api → :8000
npm run build   # tsc -b && vite build → dist/
npm run lint
```

Both must run simultaneously during development. The Vite proxy is configured in `vite.config.ts`.

---

## Architecture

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

**Key data flow note:** coordinates come from `data/language_coords.py` (a static lookup by Wikidata QID), not from the etymology APIs. If a language QID is missing from that dict, its node has no coordinates and won't appear on the map.

---

## Backend conventions

- All async — use `httpx.AsyncClient` for outbound HTTP, never `requests`.
- New data sources must implement the `EtymologySource` protocol in `services/sources/base.py`.
- Config is in `app/config.py` via `pydantic-settings`. Add new settings there; read them via `get_settings()`. Never hardcode URLs or timeouts.
- The SPARQL client in `services/sparql.py` has a TTL in-memory cache. Pass `cache_ttl=0` in tests to bypass it.

### Alembic migrations

This project currently has no database. If one is added, always generate migration files with the CLI — never by hand:

```bash
uv run --group dev alembic revision --autogenerate -m "description"
```

---

## Frontend conventions

- State: server state via TanStack Query (`useEtymology`); no global client state yet (Zustand is installed but unused).
- Map layers are defined inline in `EtymologyMap.tsx`. Keep them there unless there are more than ~8 layers.
- `MapView` instance is memoized (`useMemo(() => new MapView(...), [])`). Do not move it outside the component or pass a new instance on each render — deck.gl re-initialises its view on reference change.
- `overflow: hidden` on `html`/`body`/`#root` is intentional — prevents scrollbar thrash on high-DPI displays.
- Great-circle paths use 33 interpolation points. Arrow markers sit at the 2/3 mark of the path (`path[Math.round(path.length * 2/3)]`).

---

## Adding a language

Add an entry to `backend/app/data/language_coords.py`:

```python
"Q12345": LanguageInfo(name="Language Name", lat=0.0, lng=0.0, era=-500),
```

`era` is approximate first attestation in years (negative = BCE). `lat`/`lng` is a representative geographic centre for the language.

---

## Adding an etymology source

1. Create `backend/app/services/sources/mysource.py` implementing `EtymologySource` from `base.py`.
2. Register it in `backend/app/routers/etymology.py` in the `SOURCES` dict.
3. It's now available via `?source=mysource`.

---

## Known constraints

- Wikidata SPARQL has a public rate limit (~60 req/min). The in-memory cache (`CACHE_TTL`, default 3600s) mitigates this.
- Wikidata only has structured etymology for a subset of languages (good coverage for English, French, German, Spanish). Wiktionary tends to have better historical chains.
- The combined source merges by normalising lemmas. Words with identical forms in different languages can incorrectly deduplicate.
- `SPARQL_TIMEOUT` defaults to 55s (just under Wikidata's 60s server-side limit).
- Python 3.14 is required (specified in `backend/.python-version` and `pyproject.toml`).
