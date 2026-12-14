# ProductIntel — Frontend (Technology Galaxy)

React UI for the product-intelligence API. Development uses the local
snapshot server; the public web build uses the hosted API.

## Older Public Demo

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

## Research Workflow

- **Search** directly from the landing page or use Cmd/Ctrl + K anywhere. The same combobox supports arrow keys, retry, cancellation, and opening the top result before the request finishes.
- **Select** a company, product or catalog match. Only an unambiguous product ID within an issuer opens product research. A catalog-only hit goes to the company overview with a notice.
- **Inspect** the selected product. The comparison, revenue, evidence and scenario tabs show what is supported. The assistant can open a specific peer, and a bookmarked URL keeps that selection within the snapshot. The full comparison library is fetched on demand.
- **Verify** with `npm run typecheck`, `npm run test:research`, `npm run build` and `npm run demo:screenshots` (both local servers and Chrome required for the last command).
- **Galaxy map** (`react-force-graph-2d`) — below the landing search. Stars = companies,
  size = market cap, color = ICB subsector, halo = revenue growth, links =
  historical peer signals and product similarity (cyan = historical review, blue = model candidate).
  Choose a subsector, hover for a card, or select a node to open a company. Enable Pan & zoom to move the map without capturing normal page scroll by default.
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
