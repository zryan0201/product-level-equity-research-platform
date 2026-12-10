# ProductIntel — Frontend (Technology Galaxy)

React UI for the product-intelligence API. Development uses the local
snapshot server; the public web build uses the hosted API.

## Public demo

Published October 5, 2026:

- Main app: https://product-intel-297.netlify.app
- Offering research example: https://product-intel-297.netlify.app/research/PLTR
- Full company directory: https://product-intel-297.netlify.app/company-information

These links do not require a local server or a login. The hosted API may take
longer to respond after inactivity. This is a snapshot-based prototype, not a live
filing feed. Evidence depth varies by company; product revenue is not fabricated
when it is undisclosed. See `RESEARCH_WORKSPACE.md` for current feature boundaries.
Deployment metadata and public-browser checks are in
`verification/deployment-20261005/`.

## Run locally

```bash
cd frontend
npm ci
npm run dev        # http://127.0.0.1:5173
```

Start the API on port 8000 using the repository README first. Local development
uses that API by default and does not fall back silently to the hosted snapshot.

To point at a different/local API, edit `.env`:
```
VITE_API_BASE=http://127.0.0.1:8000
```

## What's built (v1)

- **⌘K command palette** — instant search over companies & products (`/search`),
  keyboard navigation, product/category badges.
- **Research landing** — a search-first entry point with three examples linked
  to real comparison, revenue, and evidence views.
- **Galaxy map** (`react-force-graph-2d`) — below the landing search. Stars = companies,
  size = market cap, color = ICB subsector, halo = revenue growth, links =
  historical peer signals and product similarity (cyan = historical review, violet = model candidate).
  Switch subsector clusters; hover for a card; click a star to open the company.
- **Company page** — AI insight card (each bullet shows its `basis`), revenue
  mix bars, growth & forecast with honest badges (annual-basis, reporting
  currency, ⚠ low-base effect, quality, mixed-source), products grid (toggle
  generic categories), peers with analyst notes, a "gravitational neighborhood"
  ego-galaxy, and a filing/classification panel.
- **Evidence drawer** — every page → its SEC source trail: EDGAR links +
  verbatim filing snippets. This is the "not a black box" guarantee.

## Scripts

| command | what |
| --- | --- |
| `npm run dev` | dev server with HMR |
| `npm run build` | production build → `dist/` |
| `npm run preview` | serve the built `dist/` |
| `npm run typecheck` | `tsc --noEmit` |

## Stack

React 18 · Vite · TypeScript · Tailwind · react-force-graph-2d · react-router.
Theme tokens live in `tailwind.config.js`; subsector colors + formatters in
`src/lib/format.ts`; typed API client in `src/api/`.

## Future deployments

Build is a static SPA (`npm run build` → `dist/`). Host on Vercel / Netlify /
Render Static Site. Two notes for whichever host:
1. Add an SPA rewrite (all paths → `/index.html`) so deep links like
   `/company/NVDA` work on refresh.
2. Set `VITE_API_BASE` as a build env var if the API URL changes, and tighten
   the API's CORS (`allow_origins`) to the frontend's domain.
