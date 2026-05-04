# Lexoroute

Trace the journey of a word through history. Lexoroute visualises the etymological chain of any word as an interactive geographic map — each node is a language, each edge is a borrowing or derivation, and the path curves across continents and centuries.

![dark map with green nodes and gold arcs connecting word origins across Europe, the Middle East, and Asia]

## Features

- Search any word and see its root languages plotted on a world map
- Great-circle arcs connect ancestor → descendant with animated flow
- Directed arrowheads show the direction of linguistic borrowing
- Era labels (BCE / CE) mark historical attestation
- Three data sources: **Wikidata SPARQL**, **Wiktionary**, or both combined
- Hover tooltips with language name, word form, and era
- Side panel with the full etymology tree
- Auto-flies to fit all nodes when results load

## Tech stack

| Layer | Stack |
|---|---|
| Backend | Python 3.14 · FastAPI · httpx · pydantic-settings · uv |
| Frontend | TypeScript · React 19 · Vite · Tailwind CSS 4 · Zustand · TanStack Query |
| Map | deck.gl 9 · MapLibre GL · react-map-gl · CartoDB Dark Matter tiles |

---

## Getting started

### Prerequisites

- [uv](https://docs.astral.sh/uv/) — Python package manager
- Node.js 20+ and npm

### 1. Backend

```bash
cd backend
uv run python -m uvicorn app.main:app --reload --reload-dir app
```

> **Note:** `uv run fastapi dev` may fail on Windows with a `UnicodeEncodeError` (cp1252 / emoji issue) or `Failed to canonicalize script path` (trampoline bug in uv 0.9.x). Use the `python -m uvicorn` form above as a reliable alternative.

The API starts on `http://127.0.0.1:8000`.

To override defaults, create `backend/.env`:

```env
CORS_ORIGINS=["http://localhost:5173"]
SPARQL_ENDPOINT=https://query.wikidata.org/sparql
SPARQL_TIMEOUT=55.0
CACHE_TTL=3600
```

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

The app starts on `http://127.0.0.1:5173`. The Vite dev server proxies `/api` to the backend automatically.

### Production build

```bash
cd frontend
npm run build     # outputs to frontend/dist/
```

---

## API

### `GET /api/etymology`

| Parameter | Type | Default | Description |
|---|---|---|---|
| `word` | string | required | Word to trace (1–100 chars) |
| `lang` | string | `en` | BCP-47 language code (`en`, `fr`, `de`, `es`, …) |
| `source` | string | `combined` | `wikidata` · `wiktionary` · `combined` |

**Response**

```json
{
  "word": "alcohol",
  "node_count": 5,
  "root": {
    "word": "الكحل",
    "language": "Arabic",
    "language_qid": "Q13955",
    "era": -800,
    "coordinates": [24.0, 45.0],
    "children": [ ... ]
  }
}
```

**Errors**

| Status | Meaning |
|---|---|
| 404 | No etymology found for the word |
| 408 | Wikidata SPARQL timed out |
| 502 | Upstream API error |

---

## Project structure

```
Lexoroute/
├── backend/
│   ├── app/
│   │   ├── main.py                 # FastAPI app, CORS, router registration
│   │   ├── config.py               # pydantic-settings config (reads .env)
│   │   ├── models/etymology.py     # Pydantic models
│   │   ├── routers/etymology.py    # GET /api/etymology
│   │   ├── services/
│   │   │   ├── sparql.py           # SPARQL client with in-memory TTL cache
│   │   │   ├── tree_builder.py     # Converts edge list → recursive EtymologyNode
│   │   │   ├── etymology_service.py
│   │   │   └── sources/            # wikidata.py · wiktionary.py · combined.py
│   │   └── data/language_coords.py # QID → {name, lat, lng, era}
│   ├── pyproject.toml
│   └── uv.lock
└── frontend/
    ├── src/
    │   ├── App.tsx                 # Root layout
    │   ├── api/etymology.ts        # fetchEtymology()
    │   ├── hooks/useEtymology.ts   # TanStack Query wrapper
    │   ├── types/etymology.ts      # Shared TypeScript interfaces
    │   └── components/
    │       ├── EtymologyMap.tsx    # deck.gl + MapLibre visualisation
    │       ├── EtymologyPanel.tsx  # Tree panel
    │       ├── SearchBar.tsx
    │       ├── SourceSelector.tsx
    │       └── WordTooltip.tsx
    ├── package.json
    └── vite.config.ts              # /api proxy → :8000
```

---

## Data sources

**Wikidata SPARQL** — queries Wikidata lexeme entities using the `P5191` (derived from) property. Walks up to 10 ancestor hops and fetches sibling/child forms. Supports English, French, German, Spanish.

**Wiktionary** — parses etymology sections from the Wiktionary API, extracting `{{inh}}`, `{{der}}`, and `{{bor}}` templates. Supports 40+ language codes including historical forms (Old English, Proto-Germanic, Latin, Ancient Greek, etc.).

**Combined** — runs both sources concurrently, merges by normalising lemmas, and deduplicates nodes.

---

## License

MIT
