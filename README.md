# Product-Level Equity Research Platform

**Research public companies through what they sell, what competes with it, and what the evidence actually supports.**

[Explore the demo](https://product-intel-297.netlify.app) · [Try a product comparison](https://product-intel-297.netlify.app/research/PLTR) · [Read the methodology](docs/research-methodology.md)

## The Problem

Company screeners group businesses by sector and compare them with a single peer list. But two companies can compete in one product line and have very different exposure to that market. Filings usually report revenue by segment, while product pages describe what an individual offering does. Investors need a way to connect those sources without turning a segment disclosure into a made-up product revenue number.

## Our Approach

We start with **company → segment → offering → comparable offering → evidence**. Each link answers a different question: what is sold, where it belongs in the business, how it overlaps with a competitor, and what supports that conclusion. A company-level peer, a functional product overlap, and a validated substitute are three different claims.

- **Discover and structure.** Use SEC filings, official product materials, and a standard industry taxonomy. Preserve named products, product families, and broad categories as distinct levels.
- **Compare at the right level.** Retrieve candidates using technology, deployment, and use-case signals. Keep model candidates and historical or quarantined relationships visible for audit without promoting them to verified matches.
- **Respect the revenue boundary.** Show reported amounts, scoped bounds or proxies, and assumptions separately. If an offering has no verified standalone disclosure, say so.
- **Make reasoning inspectable.** Attach sources and evidence gaps to the comparison. Scenario outputs are conditional on user inputs, not predictions or investment advice.
- **Review with a local evidence assistant.** Ask about filings, competitors, or missing evidence inside any research workspace. It ranks the current workspace's records in the browser and links to the evidence or the relevant tab. No API key, model download, or remote chat service is needed.

## 2026 Q3 Data Update

**517 of 768 Technology-universe issuers** have a reported consolidated revenue amount for a fiscal quarter ending **July 1–September 30, 2026**, with filings through **December 10, 2026**. This is a calendar **end-date window**, not a claim that companies share the same fiscal quarter. The app displays the actual start, end, currency, and EDGAR source. SEC Company Facts provided 516 records; one directly reported quarter was confirmed from an earnings exhibit.

The other 251 issuers have an explicit missing-evidence state. Quarterly company totals do not update older offering reviews, product-level disclosures, or comparable relationships. See the [quarterly source rules and refresh command](docs/research-methodology.md#quarterly-company-revenue).

## What It Looks Like

![Local home page showing case shortcuts, search, and the Technology Galaxy](docs/screenshots/local-home.png)

*Actual local run using the committed snapshot and the setup below.*

| Walkthrough | What to inspect |
| --- | --- |
| [Search for WaveLogic](docs/screenshots/local-search.png) | Product result, public company ticker, and company overview entry |
| [Compare Palantir AIP](docs/screenshots/offering-comparison.png) | Functional overlap, differences, and the source behind the comparison |
| [Check Azure revenue scope](docs/screenshots/revenue-boundary.png) | A dated disclosure, the lower-bound qualifier, and the associated evidence |
| [Verify Palantir's Q3 filing with the local assistant](docs/screenshots/q3-evidence-assistant.png) | Actual fiscal dates, reported company revenue, an EDGAR link, and the distinction from AIP revenue |

<details>
<summary>More screenshots: mobile web and revenue scenarios</summary>

[Mobile research workspace](docs/screenshots/mobile-research.png) · [Side-by-side revenue scenarios](docs/screenshots/revenue-scenarios.png)

<img src="docs/screenshots/mobile-research.png" width="260" alt="Responsive web research workspace at a mobile width">

![User-defined revenue scenarios compared side by side](docs/screenshots/revenue-scenarios.png)

</details>

## How It Works

~~~mermaid
flowchart LR
    A["SEC filings and official product sources"] --> B["Taxonomy routing and extraction"]
    B --> C["Normalized products, revenue and evidence"]
    C --> D["Candidate retrieval and review gates"]
    D --> E["Versioned snapshot and SQLite"]
    E --> F["FastAPI and full-text search"]
    F --> G["React research workspace"]
~~~

| Layer | Code | Purpose |
| --- | --- | --- |
| Data and extraction | [pipelines/technology](pipelines/technology) | ICB Technology universe, SEC retrieval, product normalization, comparative analysis and revenue evidence |
| Serving | [etl](etl), [app](app) | Build the SQLite snapshot and expose typed research, evidence, search and comparison endpoints |
| Web application | [frontend](frontend) | React and TypeScript company research, offering comparisons, evidence inspection and saved local scenarios |
| First vertical | [Ciena prototype](prototypes/mobile-evidence-pipeline) | Separate Python/Flutter prototype for Ciena matching, with Cisco and Robinhood as anchor-extraction checks |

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

Open [127.0.0.1:5173](http://127.0.0.1:5173). The home page opens with company and product search, three research examples, and the Technology Galaxy. Search for **WaveLogic** to reach Ciena, or click the **Palantir** case to open the AIP comparison and expand its evidence.

The local development server defaults to the local API even if you omit the environment variable. If port 5173 is in use, stop the other server or specify another local port in the 5100–5199 range. API docs are at [localhost:8000/docs](http://127.0.0.1:8000/docs). To regenerate the database from the separate upstream release, see the [rebuild notes](docs/research-methodology.md#rebuilding-and-testing).

With both servers running and Google Chrome installed, run **npm run demo:screenshots** from the frontend directory. The Playwright replay validates the walkthrough and writes desktop and mobile-width browser captures to **frontend/verification/local-demo**. The mobile-width screenshot is the responsive web app, not the Flutter prototype.

The [release checks](https://github.com/zryan0201/product-level-equity-research-platform/actions/workflows/verify.yml)
run the serving, extraction, and mobile backend suites, then type-check, test, and build the web app.
They use the committed snapshot and do not depend on a live crawl.

## Scope and Limits

The project serves **versioned snapshots for a Technology-focused universe**, not real-time filings, prices, or all industries. Evidence and revenue depth vary by company. The Ciena prototype exercises the full matching path and the Robinhood case demonstrates extraction portability; neither establishes cross-industry match accuracy. See the [research methodology](docs/research-methodology.md) and [historical serving notes](docs/serving-backend-notes.md) for algorithms and caveats.
