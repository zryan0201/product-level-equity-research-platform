# Product revenue evidence interface

The company page now separates named revenue, official-share derived revenue,
broader reported financial context and strict source-verified product identities. The coverage page accounts for all
768 companies, including companies without verified numeric evidence.

## Official-share derived revenue

The separate Derived revenue tab is populated only when an official source
explicitly states both the same-quarter parent revenue and a named product's share
of that exact denominator. Growth percentages, other periods and unrelated
product names are rejected. It is not an allocation based on product text.

Each derived observation displays low/mid/high, the actual formula, denominator,
source quote, date and URL. Bounds assume nearest-displayed-unit rounding of both
inputs, not statistical uncertainty or an official reported range. Direct revenue
counts exclude these rows. Names such as Unity Ad Network and Unity Vector remain
separate scopes; neither one implies revenue for specific models or future periods.

The interface preserves period, family/model granularity, rounded values, lower
bounds, geography/customer restrictions, original quotes and official links.
Existing comparable matches are shown in the new named-scope panel only when the
anchor name exactly matches that scope or a linked verified identity. The older
segment panel labels its keyword-based associations as candidates and does not
substitute unrelated company peers.

Removed from the old segment chart: synthetic company-revenue-times-current-share
history, inherited company forecasts and their illustrative uncertainty bands.
Source-backed quarter observations remain; gaps are not interpolated. Existing
company-level baseline trends remain separate and are not product forecasts.

## Local verification

```sh
npm ci
npm run typecheck
npm run build
VITE_API_BASE=http://127.0.0.1:8010 npm run dev -- --host 127.0.0.1 --port 5174 --strictPort
```

Run the sibling backend with its new audited revenue supplement on port 8010.
`scripts/verify-product-revenue.mjs` uses Playwright to test filtering, navigation,
period switches, official-share calculations, official evidence, Azure bounds, H20 partial sales, missingness,
503 recovery and mobile layouts. Install Playwright in your test environment or
set `PLAYWRIGHT_MODULE` to its installed module path. `BROWSER_CHANNEL=chrome` uses
an installed Chrome in a fresh headless test profile. Screenshots and results are
written to `verification/product-revenue/`.

## Release limitations

This update has been tested locally, not deployed to the remote app. Build with
the intended `VITE_API_BASE`; changing the local preview does not update the public
site. Existing data stays usable if the new evidence endpoint is unavailable.

The non-breaking dependency audit fixes were applied. Four dependency advisories
remain (one high, three moderate) in the existing Vite/esbuild and React Router
dependency trees. Their proposed fixes require major-version upgrades; do not use
`npm audit fix --force` as an unreviewed production upgrade. Resolve these with
dedicated migration tests before public deployment. Development preview binds
only to localhost.
