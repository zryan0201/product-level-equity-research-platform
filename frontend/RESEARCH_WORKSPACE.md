# Offering Research Demo

Added September 29, 2026. This is an additive presentation and evidence-navigation
upgrade. No source release, legacy database, extraction model or revenue estimate
was changed. The original company, galaxy and coverage pages remain available.

## Demo routes

The current workspace was published on October 5, 2026 at
https://product-intel-297.netlify.app/research/PLTR. The public directory is
https://product-intel-297.netlify.app/company-information. Both use the hosted
backend at https://product-intel-api.onrender.com and work without this computer.
The following local URLs remain available for development:

- `http://127.0.0.1:5175/research/PLTR`: AIP Chatbot Studio versus Microsoft Foundry
  Agent Service. The relationship is an analyst inference about partial functional
  overlap, not a validated substitution or whole-platform equivalence.
- `http://127.0.0.1:5175/research/NVDA`: Blackwell family revenue and a GB200 versus
  MI350X comparison. Family revenue is never assigned to the individual component.
- `http://127.0.0.1:5175/research/MSFT?view=scenario`: Azure's disclosed lower bound
  cannot be used as an exact scenario baseline.
- `http://127.0.0.1:5175/research/ACN`: partner technology is distinguished from a
  competing offering.
- `http://127.0.0.1:5175/research/AAPL`: the general machine-checked evidence layer,
  with its partial-catalog label and existing scoped revenue references.

The name-or-ticker search and the company directory's research links work across
the full canonical company universe (768 companies in the verified snapshot).
The lookup reads the directory dynamically; it is not limited to the example links.
Deep editorial
profiles are still limited to the four existing selected companies. Empty catalogs
remain empty rather than promoting generic categories or unchecked legacy names.
Companies without an offering profile open on their available financial context.
The offering ID and selected view are retained in the URL for repeatable navigation.

## What changed

1. A research workspace connects selected offerings, comparison evidence and
   financial boundaries in one view.
2. Comparison panels retain the exact anchor component, overlap, differences,
   evidence basis, and limits on substitutability. Machine candidates and partner
   relationships are separately labeled. No probability score is fabricated.
3. Revenue views separate named references from broader reporting context, with
   explicit dates, currency, precision, geography and customer coverage. Scopes are
   not assumed additive. An offering-specific amount is never inferred by fuzzy
   matching a revenue label.
   General companies now retain all available reporting dimensions, including
   segments, geography and product/service categories, rather than company totals
   alone. The dimension filter restricts periods to actual disclosures, including
   annual-only breakdowns. Curated profiles retain their reviewed scope definitions;
   broader context is never promoted into a selected-product match. Existing
   product-revenue context is a fallback when company context is absent, even if
   named references exist. Snapshot qualifiers and XBRL context are preserved.
4. Evidence readiness, recorded catalog changes and source excerpts are visible.
   Missing effective dates remain unknown. There is no live-monitoring claim.
5. Research briefs and scenarios can be downloaded as JSON, including sources,
   baseline provenance, assumptions and non-allocation policies.

## Your revenue scenario

The two primary views are now Product comparison and Your scenario, followed by
Revenue boundaries and Evidence & gaps. Existing route IDs remain unchanged.
The user must select an explicit, positive reported baseline, a future target
window and acknowledge the activity-times-yield assumptions before any result appears:

`conditional_revenue = reported_scope_revenue * (1 + activity_change / 100) * (1 + realized_price_change / 100)`

The calculation keeps the original reporting scope, currency and period type.
Future windows are shifted from the baseline calendar (three months for a quarter,
12 months for an annual period), preserve month-end dates, and are explicitly
assumed rather than issuer-confirmed fiscal calendars. Windows may already be in
progress but must end in the future; assumptions cover the full window, including
elapsed time. Inputs are cumulative changes from the chosen historical baseline,
not annual growth rates. No compounding, annualization, day-count scaling or
actual-to-date blending is performed. Only full-quarter (75-105 days) or full-year
(350-380 days) baselines are eligible. Partial/YTD periods, impossible dates,
future baseline periods and future filing dates are blocked. Old baselines carry
an explicit staleness warning rather than becoming current run rates.
It assumes unchanged mix, FX, revenue recognition and other drivers. Activity is
limited to +/-50% and realized yield to +/-30% in this demonstration. Those are
input-control limits, not estimated uncertainty bounds. Results have no assigned
probability and are not investment recommendations, fitted forecasts, product
allocations or estimates of competitor-driven revenue transfer.

Lower bounds, unknown values, negative or zero baselines, nonfinite inputs,
unsupported qualifiers, derived/estimated amounts and missing provenance are
blocked. Rounded disclosures retain their qualification. Changing the baseline or
offering resets the assumptions and acknowledgement; changing the future window
requires acknowledgement again.

Up to 12 named scenarios per company can be saved in the current browser, edited,
deleted with confirmation, and exported with their exact baseline and source
snapshot. No scenario data is sent to the API or cloud. Up to three views can be
compared only when company, baseline/source evidence, currency and target window
match exactly. These are user views, not automatically assigned bear/base/bull
probabilities. Refresh retains saved scenarios, while company storage is isolated.
Exports include notes, assumptions, target dates and classification as a
user-assumption revenue scenario, never a fitted model forecast.

Saved evidence is compared with the current supplied anchors before any numeric
comparison. Changed/unavailable baselines remain exportable but are excluded from
the comparison; their results are not silently recomputed with new facts. Past
scenarios retain their original calculation date. Invalid/unsupported storage and
quota failures are explicit and never silently overwrite an existing book.

## Implementation and verification

The front end consumes the existing company, offering, company-information and
product-revenue APIs. Supplemental request failures are reported explicitly and do
not erase available evidence. The October 5 comparison integration adds the
read-only `/companies/{ticker}/comparison-library` endpoint without changing the
database schema or existing serving policies.

- `src/pages/ResearchPage.tsx`: workspace and source inspection.
- `src/components/ComparisonLibrary.tsx`: complete legacy/new comparison union,
  filtering, pagination, provenance inspection and full-record JSON export.
- `src/components/RevenueScenarios.tsx`: future-window selector, personal scenarios,
  storage/error handling, editing and same-basis comparison.
- `src/lib/scenarios.ts`: period validation, conditional calculations, strict
  evidence matching, local storage contract and portable scenario exports.
- `src/pages/research.css`: responsive layout.
- `src/lib/research.ts`: deterministic adapters, evidence boundaries and scenario
  eligibility/calculation rules.
- `scripts/research.test.mjs`: unit tests and adaptation over all 768 records.
- `scripts/scenarios.test.mjs`: dates, partial periods, storage, mathematical
  boundaries and eligibility checks over the company universe.
- `scripts/verify-scenarios.mjs`: browser persistence, arithmetic, comparison
  restrictions, source changes, company isolation and storage failures.
- `scripts/verify-research.mjs`: browser regression, downloads, lower-bound gates,
  API failure states, responsive widths and protected-input hash verification.
- `scripts/verify-research-universe.mjs`: checks the directory against the canonical
  database, then opens every company's live research route and all four tabs.
  It validates five API responses, company identity, comparison counts, viewport
  overflow and explicit scenario selection. It writes per-company CSV coverage
  and a JSON audit to `verification/research-universe/`.

From this frontend directory:

```sh
npm run typecheck
npm run test:research
npm run build
```

For browser tests, install Playwright and Chrome in the test environment, then run:

```sh
UI_BASE=http://127.0.0.1:5175 API_BASE=http://127.0.0.1:8011 BROWSER_CHANNEL=chrome node scripts/verify-research.mjs
UI_BASE=http://127.0.0.1:5175 API_BASE=http://127.0.0.1:8011 BROWSER_CHANNEL=chrome node scripts/verify-research-universe.mjs
UI_BASE=http://127.0.0.1:5175 API_BASE=http://127.0.0.1:8011 BROWSER_CHANNEL=chrome node scripts/verify-comparison-library.mjs
UI_BASE=http://127.0.0.1:5175 API_BASE=http://127.0.0.1:8011 BROWSER_CHANNEL=chrome node scripts/verify-scenarios.mjs
```

`PLAYWRIGHT_MODULE` can point to an existing Playwright package. Screenshots and
machine-readable results are written to `verification/research/`. The existing
revenue-page suite remains in `scripts/verify-product-revenue.mjs`.

The local Vite preview uses `VITE_API_BASE=http://127.0.0.1:8011`. The public build
uses `VITE_API_BASE=https://product-intel-api.onrender.com`. Do not deploy a build
pointing at localhost. The October 5 release promoted the tested existing evidence
snapshots without refreshing or expanding their underlying data. Backend commit
`e0a230e886233bfa772797936cf5fb5abfe8ea91` was published from an isolated checkout;
the original working tree was not reset or replaced. The hosting metadata and
rollback identifiers are saved in `verification/deployment-20261005/release.json`.
Browser tests accept `VERIFY_OUT` to keep hosted checks separate from local ones.

## All-company feature coverage

The October 5 integration audit covers 768 canonical companies, not only the active
display subset. Availability is deliberately distinct from data depth:

| Capability in this research layer | Companies |
| --- | ---: |
| Research route and all four views | 768 |
| Source-backed reporting context | 715 |
| At least one source-checked named offering or editorial offering | 162 |
| Selected editorial comparison profile | 4 |
| Machine comparison candidates (not validated substitutes) | 7 |
| Offering linked to at least one named-scope revenue reference | 6 |
| Legacy company-comparison records accessible in the integrated library | 701 |
| Legacy product-comparison records accessible in the integrated library | 630 |

Counts distinguish the guarded evidence layer from the explicitly labeled legacy
comparison library. All other companies retain explicit empty/partial states and access to
their company overview. The 715 companies with reporting context have disclosed
scopes, not necessarily verified individual-product revenue or forecasts. The new
future-window workflow applies its additional full-period and date eligibility gates.
The audit is repeatable and discovers the current universe; no company is made
complete simply by passing a rendering check.

## Boundaries that remain

This release improves inspectability and consistency, not source coverage or
measured semantic accuracy. It does not establish a competitive moat, independently
validate substitutes, discover new product revenues, run a trained model, or refresh
filings. Those claims require additional data and a held-out benchmark. Public
competitor documentation is not sufficient to claim our accuracy exceeds theirs.

## Combined comparable library and classroom walkthrough

The original selected-offering analysis remains the default for PLTR. In
Product comparison, switch to Complete comparable library to inspect the
company-wide history alongside the newer evidence layer. A replayable URL is
`https://product-intel-297.netlify.app/research/PLTR?view=compare&comparison=library`.
The company overview also links directly to this library.

The read-only adapter in `../app_backend/app/comparison_library.py` accounts for
all 4,481 legacy company records (701 anchors) and 14,235 product-match records
(630 anchors). These are record counts, not counts of independently validated
competitors. Exact identity duplicates within the same origin and scope are
grouped; every original row ID, source label, score, tier and conflicting judgment
remains inspectable and exportable. There is no maximum-score merge or implicit
inheritance from a human-reviewed company pair to its products. Old retrieval
scores are not probabilities and old tier labels do not supply missing evidence.

PLTR retains eight legacy company records and 21 legacy product records in a
clearly labeled audit-only view, plus three source-backed analyst comparisons.
Its quarantine policy remains unchanged: legacy relationships are accessible
for inspection but are not automatically accepted. The old peer APIs and graph
still suppress quarantined edges. Missing serving policy fails closed; missing
machine evidence produces an explicit partial-library status, not a false zero.

Suggested five-minute classroom sequence:

1. Open PLTR, choose AIP, and show the description and evidence chain. Distinguish
   the named platform from its AIP Chatbot Studio component.
2. Compare that component with Microsoft Foundry Agent Service. Explain the
   functional overlap, scope differences and linked vendor documentation; do not
   describe it as proven interchangeability.
3. Switch to Complete comparable library. Show the separate company, product and
   category scopes. Enable audit-only groups to demonstrate the retained PLTR
   history and explain why uncertain records are visible but not promoted.
4. Open Revenue boundaries. Show actual reporting dimensions and periods,
   including geographic/customer scopes where available. These are not AIP or
   Foundry revenues. Then open Your scenario, select a disclosed baseline and
   future window, acknowledge assumptions, and save three personal views for
   side-by-side comparison. This is a conditional scenario, not a fitted forecast.
5. Open Evidence & gaps, inspect original sources, then return to the library
   and export all records. The export includes filtered-out records and serving
   policies, supporting reproducibility rather than hiding inconvenient evidence.

The same interface works for the full 768-company universe; catalog depth and
peer evidence vary. This integration recovers discoverability, not new extraction
coverage or a measured improvement in relationship accuracy.

Release verification: 84 backend tests, 16 research-adapter tests, 768 browser
company checks, 3,840 API checks and 3,072 research-tab checks passed. The eight
new comparison interaction checks passed both locally and on the public site,
including PLTR audit access, full export, exact-offering filters, legacy duplicate
provenance, missing-source handling and 320/390/820/1440-pixel layouts. Original
research and product-revenue regression suites passed. Protected snapshots and
the database were unchanged. Local results are under
`verification/comparison-integration/`; public checks and rollback metadata are
under `verification/deployment-comparables-20261005/`.
The backend extension is commit `be9f785fff5693db3a4c9963b853aea5e2eb4acf`;
the tested frontend deployment is `6ac432b70ad14743f61203ce`.

## Personal scenario release verification

Published October 6, 2026 (UTC), frontend deployment
`6ac44ce77c92efa9a2a70258`. Backend commit and source snapshots are unchanged.
The main entry points are:

- https://product-intel-297.netlify.app/research/PLTR?view=scenario
- https://product-intel-297.netlify.app/research/NVDA?view=scenario

Type checking, the production build and all 25 research/scenario unit tests passed.
The local audit opened all 768 company pages, checked 3,840 API responses and
3,072 research views with zero failures and unchanged protected input hashes.
The exact hosted draft passed the original research suite, all eight comparable
library checks and seven scenario workflow checks. The seven scenario checks
also passed on the stable public URL after publication. They cover persistence,
edits, company isolation, incompatible-period blocking, changed baseline handling,
quota/corrupt-storage failures and 320/390/820/1440-pixel layouts.

Results and screenshots: `verification/scenario-integration/`,
`verification/revenue-scenarios/` and
`verification/deployment-scenarios-20261006/`. The latter includes release and
rollback metadata. Passing these checks establishes application behavior, not
forecast accuracy, comprehensive product revenue coverage or a fitted model.
