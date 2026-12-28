# ProductIntel — Frontend

React UI for the product-intelligence API. Development uses the local
snapshot server; the public web build uses the hosted API.

[Hosted demo](https://product-intel-297.netlify.app) · [Install the full app](../README.md#run-it) · [Live directory and SEC configuration](../DEPLOY.md#optional-live-features)

The hosted site includes a scheduled SEC directory and optional live research functions. The default local catalog uses the included snapshot. A standalone frontend build is not a replacement for the API or those functions.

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

Use **Web products** to compare official vendor pages and **Discover online** for filing-level evidence. See the [research workflow, coverage limits and live checks](../README.md#product-competitor-search).

- **Search** directly from the landing page or use Cmd/Ctrl + K anywhere. The same combobox supports arrow keys, retry, cancellation, and opening the top result before the request finishes.
- **Select** a company, product or catalog match. Only an unambiguous product ID within an issuer opens product research. A catalog-only hit goes to the company overview with a notice.
- **Inspect** the selected product. The comparison, revenue, evidence and scenario tabs show what is supported. The assistant can open a specific peer, and a bookmarked URL keeps that selection within the snapshot. The full comparison library is fetched on demand.
- **Verify** with `npm run typecheck`, `npm run test:research`, `npm run build` and `npm run demo:screenshots` (both local servers and Chrome required for the last command).
- **Company page** — AI insight card (each bullet shows its `basis`), revenue
  mix bars, growth & forecast with honest badges (annual-basis, reporting
  currency, ⚠ low-base effect, quality, mixed-source), products grid (toggle
  generic categories), peers with analyst notes, and a filing/classification panel.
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

React 18 · Vite · TypeScript · Tailwind · react-router.
Theme tokens live in `tailwind.config.js`; subsector colors + formatters in
`src/lib/format.ts`; typed API client in `src/api/`.

## Deployment

Use the [repository deployment guide](../DEPLOY.md#hosted-deployment) for the frontend build, server-side functions, API origin and publication checks.
