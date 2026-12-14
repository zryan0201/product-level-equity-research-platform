# Product-Level Equity Research Platform

**A capstone that turns SEC filings and product documentation into an auditable map of what public companies sell, how their products compete, and what revenue they actually disclose.**

[2-page portfolio brief (PDF)](docs/product-intel-portfolio-brief.pdf) · [Engineering case study](docs/engineering-case-study.md) · [Run locally](#run-it) · [Release checks](https://github.com/zryan0201/product-level-equity-research-platform/actions/workflows/verify.yml)

| Company universe | 2026 Q3 filing coverage | Browser verification |
| :--- | :--- | :--- |
| **768** Technology issuers searchable | **517 / 768** with reported consolidated company revenue | **3,072** research views rendered across all 768 issuers |

*Search coverage, filing coverage, and rendering coverage measure different things. None is a measure of matching accuracy. See the [validation record](docs/verification/q3-2026.json).*

## A 60-Second Walkthrough

Start with the [actual research workspace](docs/screenshots/workspace-assistant.png). The Palantir example demonstrates the critical product decision: **keep the comparison, the disclosure, and the inference separate.**

1. **Find a product.** Type `Blue Planet` and press Enter to open the exact Ciena product. Compare that with [WaveLogic](docs/screenshots/local-search.png): it has a catalog hit but no unique research profile, so the interface explains why it opens Ciena instead.
2. **Inspect the comparison.** Open [Palantir AIP Chatbot Studio vs. Microsoft Foundry Agent Service](docs/screenshots/offering-comparison.png). The workspace identifies overlap in agent-building workflows, explains the differences, and does not claim the two products are proven substitutes.
3. **Verify the financial boundary.** The [Q3 filing card and local assistant](docs/screenshots/workspace-assistant.png) link to Palantir's filing and label its revenue as company-wide, not AIP revenue. [Azure's scoped disclosure](docs/screenshots/revenue-boundary.png) shows how the same UI preserves a reported lower bound rather than treating it as an exact value.

![ProductIntel search with product comparison, revenue and evidence examples](docs/screenshots/local-home.png)

*Actual browser captures: [mobile search](docs/screenshots/mobile-home.png) · [product comparison](docs/screenshots/offering-comparison.png) · [mobile workspace](docs/screenshots/mobile-research.png) · [local assistant](docs/screenshots/workspace-assistant.png) · [saved scenarios](docs/screenshots/revenue-scenarios.png).*

## What Makes It Different

Company screeners usually compare issuers at a sector or company level. Filings usually report by segment; product pages describe individual offerings. This project connects the two without claiming that every product has a disclosed revenue line or that similar products are interchangeable.

- **Scope is part of the data model.** Company, segment, product family, and offering are distinct. Reported amounts, lower bounds, broader context, and user assumptions stay separate.
- **Similarity enters a review queue, not a conclusion.** The comparison library preserves provenance and review status. Functional overlap, historical records, and ecosystem ties do not become validated substitutes.
- **The assistant works on evidence you can inspect.** It ranks records in the browser for the selected issuer or offering, suggests what to verify, and links back to sources. No API key or generative model is required.

## How It Works

~~~mermaid
flowchart LR
    A["SEC filings and official product sources"] --> B["Industry routing and extraction"]
    B --> C["Scoped records and evidence"]
    C --> D["Candidate retrieval and review gates"]
    D --> E["Versioned data + SQLite"]
    E --> F["FastAPI + FTS5 search"]
    F --> G["React research workspace"]
    G --> H["Local evidence ranking"]
~~~

| Engineering area | Start here | What to look for |
| --- | --- | --- |
| Extraction and freshness | [Technology pipeline](pipelines/technology) · [Quarterly SEC refresh](etl/refresh_quarterly_filings.py) | Join issuer by CIK; reject year-to-date, conflicting, and post-cutoff facts; keep the filing link |
| Policy and serving | [Comparison library](app/comparison_library.py) · [Search API](app/routers/search.py) | Keep quarantined relationships auditable without letting them reappear as approved peers |
| Research and evidence UX | [Research workspace](frontend/src/pages/ResearchPage.tsx) · [Local ranking](frontend/src/lib/localResearch.ts) | Compare offerings, inspect source scope, test scenarios, and export a reproducible brief |
| Vertical prototype | [Ciena Python/Flutter pipeline](prototypes/mobile-evidence-pipeline) | Full Ciena comparison workflow; Cisco and Robinhood exercise anchor extraction, not cross-industry match accuracy |

## Data and Verification

The **2026 Q3 release** selects actual fiscal quarters ending July 1 to September 30, with filings through December 10, 2026. SEC Company Facts supplied 516 amounts; one additional quarter was verified from an [SEC-filed earnings exhibit](https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm). Missing coverage is explicit for the other 251 issuers. This update does **not** re-date older product evidence or validate new competitive relationships. [Selection rules and refresh steps](docs/research-methodology.md#quarterly-company-revenue).

The release check covers API and ETL contracts, extraction, the mobile backend, and the TypeScript build. The browser sweep additionally exercised all four research views for every issuer. It did not evaluate production traffic or measure matching accuracy. See the [engineering case study](docs/engineering-case-study.md#validation-and-limitations) for evidence depth and the next evaluation milestone.

## Run It

Use Python 3.11+ and Node.js 22.12 or newer. The committed serving snapshot supports local exploration without rebuilding the upstream crawl. Start the API from the repository root:

~~~sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest tests -q
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
~~~

In a second terminal, start the web app:

~~~sh
cd frontend
npm ci
VITE_API_BASE=http://127.0.0.1:8000 npm run dev
~~~

Open [127.0.0.1:5173](http://127.0.0.1:5173). Search directly, or use **Cmd/Ctrl + K** from any page. Try **AIP**: the exact ticker (Arteris) and Palantir's product are distinct results. Use the arrow keys to choose the product and press Enter. **Export brief** saves the evidence, current selection and company update as JSON, not a prediction.

Research opens the most relevant available view: peer comparison, then named revenue, then evidence. A company without a named product opens reporting context. Explicit links take priority. The complete comparable library loads only when opened, and selecting a different product within that library preserves its filters. The local assistant ranks evidence in the browser; it does not call a hosted model.

The local development server defaults to the local API even if you omit the environment variable. If port 5173 is in use, stop the other server or specify another local port in the 5100–5199 range. API docs are at [localhost:8000/docs](http://127.0.0.1:8000/docs). The local serving demo needs no SEC re-crawl or AI credentials. An end-to-end upstream data rebuild has [separate requirements](docs/research-methodology.md#rebuilding-and-testing).

With both servers running and Google Chrome installed, run **npm run demo:screenshots** from the frontend directory. The Playwright replay validates the walkthrough and writes desktop and mobile-width browser captures to **frontend/verification/local-demo**. The mobile-width screenshot is the responsive web app, not the Flutter prototype.

The [older hosted preview](https://product-intel-297.netlify.app) is not the release shown above. Use the screenshots or a local run to review the latest UI. This is a research tool, not a real-time market feed or investment recommendation.
