# Contributing to Lexoroute

Thanks for your interest in improving Lexoroute! This project traces the journey
of a word through history as an interactive etymology map. Contributions of all
kinds are welcome — bug fixes, new languages, new data sources, UI polish, and docs.

## Ways to contribute

- **Add a language** — the most common and most welcome contribution. See
  [Adding a language](#adding-a-language) below.
- **Add an etymology source** — see [Adding a source](#adding-an-etymology-source).
- **Fix a bug or improve the map** — open an issue first if it's a larger change.
- **Improve docs** — typos and clarifications are always appreciated.

## Getting set up

You'll need [uv](https://docs.astral.sh/uv/) (Python 3.14) and Node.js 20+.

```bash
# Backend — terminal 1
cd backend
uv run python -m uvicorn app.main:app --reload --reload-dir app   # :8000

# Frontend — terminal 2
cd frontend
npm install
npm run dev                                                        # :5173
```

Copy `backend/.env.example` to `backend/.env` if you want to enable the optional
AI source or Neo4j cache. Neither is required to run the app.

## Project layout

The README has a full [project structure](./README.md#project-structure)
breakdown. In short: `backend/app` is a FastAPI service, `frontend/src` is a
React 19 + deck.gl app. Architecture, data flow, and conventions live in
[docs/architecture.md](./docs/architecture.md).

## Adding a language

Add an entry to `backend/app/data/language_coords.py`:

```python
"Q12345": LanguageInfo(name="Language Name", lat=0.0, lng=0.0, era=-500),
```

- `era` is approximate first attestation in years (negative = BCE).
- `lat` / `lng` is a representative geographic centre for the language.
- The QID is the Wikidata identifier for the language.

A node only appears on the map if its language QID is in this dict, so this is
how you get new languages to show up.

## Adding an etymology source

1. Create `backend/app/services/sources/mysource.py` implementing the
   `EtymologySource` protocol from `base.py`.
2. Register it in `backend/app/routers/etymology.py` in the `SOURCES` dict.
3. It's now available via `?source=mysource`.

All outbound HTTP must be async — use `httpx.AsyncClient`, never `requests`.

## Coding conventions

**Backend**
- Everything is async.
- New config goes in `app/config.py` (pydantic-settings); read it via the
  settings object. Never hardcode URLs or timeouts.
- Don't commit secrets — `.env` is gitignored; update `.env.example` instead.

**Frontend**
- Server state via TanStack Query; map layers stay inline in `EtymologyMap.tsx`.
- Run `npm run lint` before pushing.

## Pull request process

1. Fork the repo and create a branch off `main`.
2. Keep PRs focused — one logical change per PR.
3. Make sure `npm run build` (frontend) and the backend start cleanly.
4. Write a clear PR description: what changed and why. Link any related issue.
5. Be kind in review. We're all here to learn.

## Reporting bugs and requesting features

Use the [issue templates](https://github.com/Prhmma/Lexoroute/issues/new/choose).
For security issues, please read [SECURITY.md](./SECURITY.md) instead of opening
a public issue.

## License

By contributing, you agree that your contributions will be licensed under the
[MIT License](./LICENSE).
