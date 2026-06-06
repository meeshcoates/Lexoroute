# Lexoroute — frontend

The React 19 + TypeScript single-page app that renders the etymology map. It
talks to the FastAPI backend over `/api` and draws the word's language chain as
great-circle arcs on a deck.gl + MapLibre map.

For the project overview, screenshots, and deployment, see the
[root README](../README.md).

## Stack

- **React 19** + **TypeScript** + **Vite**
- **deck.gl 9** + **MapLibre GL** + **react-map-gl** — map and layers
- **TanStack Query** — server state / caching
- **Tailwind CSS 4**

## Develop

```bash
npm install
npm run dev      # http://127.0.0.1:5173
```

The dev server proxies `/api` to the backend on `:8000` (see
[vite.config.ts](./vite.config.ts)), so run the backend alongside it — see the
[root README](../README.md#1-backend).

## Scripts

| Command | What it does |
|---|---|
| `npm run dev` | Start the Vite dev server with HMR on `:5173` |
| `npm run build` | Type-check (`tsc -b`) and build to `dist/` |
| `npm run preview` | Serve the production build locally |
| `npm run lint` | Run ESLint |

## Where things live

- `src/components/EtymologyMap.tsx` — deck.gl layers over the MapLibre basemap
- `src/components/EtymologyPanel.tsx` — the etymology tree side panel
- `src/hooks/useEtymology.ts` — TanStack Query wrapper, cached by `[word, source]`
- `src/api/etymology.ts` — `fetchEtymology()` API client
- `src/types/etymology.ts` — shared TypeScript interfaces

Map layers are kept inline in `EtymologyMap.tsx` by convention. See
[docs/architecture.md](../docs/architecture.md#frontend-conventions) for the
frontend conventions (memoized `MapView`, great-circle path details, etc.).
