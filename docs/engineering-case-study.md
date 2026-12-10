# Engineering Case Study: Product-Level Equity Research

[Repository overview](../README.md) · [Shareable portfolio brief](product-intel-portfolio-brief.pdf) · [Research methodology](research-methodology.md)

## The Problem and the Design Choice

A sector peer list cannot tell an analyst which products overlap, and a segment revenue table cannot establish what a single product earns. The project joins company and product evidence without joining unrelated financial scopes. The Ciena prototype exposed three concrete failure modes: generic source pages passing as references, broad segment totals appearing to describe a named product, and technical overlap being mistaken for a proven substitute. Those failures shaped the model and review gates.

**The core model** is issuer → segment → offering → comparable offering → evidence. A company can have multiple reporting dimensions, and a comparison can be narrower than an offering (for example, component against component). The workflow preserves identifiers, source URLs, reporting periods, and evidence status so the answer can be inspected and reproduced.

## Trace One Claim End to End

**Question: Can I use Palantir's Q3 filing to compare AIP revenue with Microsoft Foundry Agent Service?**

| Stage | What the system does | What a reviewer can inspect |
| --- | --- | --- |
| Resolve the issuer | Use ticker lookup and company identity; the quarterly refresh joins the SEC issuer by CIK. | [FTS5 search](../app/routers/search.py) and [SEC refresh](../etl/refresh_quarterly_filings.py) |
| Find a relevant offering pair | The editorial comparison identifies partial overlap for AIP **Chatbot Studio** and Microsoft **Foundry Agent Service**, rather than treating two entire platforms as equivalent. | [Comparison screen](screenshots/offering-comparison.png) and [comparison library](../app/comparison_library.py) |
| Check the reporting scope | Palantir reported **USD 2,313,411,000** for July 1 to September 30, 2026. That is consolidated **company** revenue; the selected AIP comparison does not establish a standalone product figure. | [SEC 10-Q](https://www.sec.gov/Archives/edgar/data/1321655/000132165526000048/pltr-20260930.htm), [quarterly tests](../tests/test_quarterly_filings.py), and [scope adapters](../frontend/src/lib/research.ts) |
| Return the evidence, not a guess | The assistant's filing and product-revenue queries return separate scoped records. A user can open EDGAR or the relevant view, then export a brief with the quarter's provenance. | [Live local capture](screenshots/q3-evidence-assistant.png), [client-side ranking](../frontend/src/lib/localResearch.ts), and [browser walkthrough](../frontend/scripts/verify-demo.mjs) |

The answer is **no**: the filing supports the company total, and the offering evidence supports a qualified functional comparison. Neither supports a same-scope product revenue comparison or a claim of substitution.

## Implementation Trail

This was a team capstone. The commit links below show implementation and verification work recorded under [@zryan0201](https://github.com/zryan0201), so reviewers can go directly from each milestone to the code and tests.

| Milestone | Engineering work a reviewer can inspect |
| --- | --- |
| **Prototype and routing** | [Ciena workflow](../prototypes/mobile-evidence-pipeline/README.md): source inventory, schema-based extraction, industry routing, candidate matching, listed-peer eligibility, and review payload. The Ciena audit evaluated 42 pairs and retained 14 for review across five eligible peers. Cisco and Robinhood checked anchor extraction separately. |
| **Company and product research at scale** | [Policy and comparison release](https://github.com/zryan0201/product-level-equity-research-platform/commit/be9f785fff5693db3a4c9963b853aea5e2eb4acf): search and offering exploration surface multiple evidence layers. Legacy matches remain auditable without overwriting the qualified modern relationship. |
| **Quality gates and reproducible serving** | [Regression and serving hardening](https://github.com/zryan0201/product-level-equity-research-platform/commit/51ecf78aad44d37643d4c01534bae70a85fd470a): fail closed on unavailable comparison policy, hold out unreconciled periods, and verify API, extraction and web builds. [Read-only serving and ETL](../etl/build_database.py) keep the review demo separate from collection. |
| **2026 Q3 release and local assistant** | [Release implementation](https://github.com/zryan0201/product-level-equity-research-platform/commit/66dca4af5445185b38998db4c567643e5cb29705): add a fiscal-windowed overlay and reviewed-exhibit fallback; surface filing provenance; rank evidence in the browser without a remote chat service. |

## Decisions and Tradeoffs

- **Precision before coverage.** Quarterly updates require an identified issuer, a 75–105 day fiscal period, a qualifying quarter end, source provenance, and filing availability by cutoff. The refresh does not fill gaps by subtracting year-to-date totals or converting currencies. Older offering evidence retains its own date.
- **Separate retrieval from judgment.** Rank comparison candidates and preserve analyst inference, identity-only candidates, partners, and quarantined history as distinct states. Keep disallowed relationships available for inspection but not automatically accepted.
- **Run the risky work offline.** A versioned SQLite database and compact SEC overlay allow the web app to serve data without a live crawl. The local evidence assistant ranks already-loaded records using deterministic lexical scoring and handles vetted uncertainty without generating new financial claims.
- **Keep scenario analysis conditional.** A scenario requires a disclosed baseline, an explicit future window and user assumptions. A lower bound is not a point estimate, and a competitor relationship does not imply revenue transfer.

## Validation and Limitations

| Validation layer | Observed result | Interpretation |
| --- | --- | --- |
| Browser corpus sweep | 768 of 768 issuers, 3,072 views and 3,840 API checks; no failures in the run. | Four research views opened for every issuer. This measures functional coverage, not extraction accuracy. |
| Quarterly overlay | 517 reported company revenue amounts; 239 without an eligible fact, 11 without a CIK, and one absent Company Facts record. | Missing is not zero. Issuers report different fiscal periods. |
| Offering evidence | 162 issuers had named offerings, four had selected editorial profiles, and six had named revenue references in the audited snapshot. | Some issuers are searchable with financial context but no validated offering evidence. |
| Regression | API/ETL, extraction, prototype backend and web checks passed on [GitHub Actions](https://github.com/zryan0201/product-level-equity-research-platform/actions/runs/48597376737). | Runtime demo uses committed snapshots; some extraction tests require raw caches that are not distributed. |

See the [dated validation record](verification/q3-2026.json) and [browser sweep script](../frontend/scripts/verify-research-universe.mjs) for exact counts and the reproduction path. An honest next step is an analyst-labeled benchmark that measures identity, comparison precision, abstention, and revenue-scope correctness separately across verticals.

## Reproduce the Core Claims

Start the two local services from the [README](../README.md#run-it). Visit `/research/PLTR` at the frontend URL. Open the local evidence assistant, select **Quarterly SEC filing**, then switch to **Product revenue** to see what is not disclosed. No network crawl, credentials, or model download is required for this snapshot.

```sh
curl -fsS 'http://127.0.0.1:8000/search?q=WaveLogic&kind=product'
curl -fsS 'http://127.0.0.1:8000/companies/PLTR/quarterly-update'
curl -fsS 'http://127.0.0.1:8000/quarterly-updates'
```

For a full browser replay, run `npm run demo:screenshots` from the frontend with Chrome installed. To repeat the full issuer sweep from the same folder, set `UI_BASE=http://127.0.0.1:5173` and `API_BASE=http://127.0.0.1:8000` and run `node scripts/verify-research-universe.mjs` (requires the SQLite CLI). The [methodology](research-methodology.md#rebuilding-and-testing) covers upstream rebuild requirements separately.

The shareable brief is rebuilt with `python docs/portfolio/render_brief.py` (optional `reportlab` dependency). It uses the checked-in browser capture and release measurements.
