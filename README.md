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

## What It Looks Like

![Product-level comparison showing functional overlap, revenue limits, and source evidence](docs/screenshots/offering-comparison.png)

*Example from the research workspace: two offerings can share a function without having validated substitution or comparable revenue.*

<details>
<summary>More screenshots: mobile layout and revenue scenarios</summary>

[Mobile research workspace](docs/screenshots/mobile-research.png) · [Side-by-side revenue scenarios](docs/screenshots/revenue-scenarios.png)

<img src="docs/screenshots/mobile-research.png" width="260" alt="Mobile view of the offering comparison and evidence">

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

The committed serving snapshot supports local exploration without rebuilding the upstream crawl. Start the API from the repository root:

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

Open the Vite URL printed in the terminal. API docs are at [localhost:8000/docs](http://127.0.0.1:8000/docs). To regenerate the database from the separate upstream release, see the [rebuild notes](docs/research-methodology.md#rebuilding-and-testing).

The [release checks](https://github.com/zryan0201/product-level-equity-research-platform/actions/workflows/verify.yml)
run the serving, extraction, and mobile backend suites, then type-check, test, and build the web app.
They use the committed snapshot and do not depend on a live crawl.

## Scope and Limits

The production demo serves **historical snapshots for a Technology-focused universe**, not live filings or all industries. Evidence and revenue depth vary by company. The Ciena prototype exercises the full matching path and the Robinhood case demonstrates extraction portability; neither establishes cross-industry match accuracy. See the [research methodology](docs/research-methodology.md) and [historical serving notes](docs/serving-backend-notes.md) for algorithms and caveats.
