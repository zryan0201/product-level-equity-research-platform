# Product-Level Equity Research Platform

**A capstone that turns SEC filings and product documentation into an auditable map of what public companies sell, how their products compete, and what revenue they actually disclose.**

[Install locally](#run-it) · [Demo checklist](GETTING_ONLINE.md) · [Open ProductIntel](https://product-intel-297.netlify.app) · [Compare products](https://product-intel-297.netlify.app/research/PLTR?view=compare&offering=PLTR%3Aaip#comparison) · [SEC refresh status](https://github.com/zryan0201/product-level-equity-research-platform/actions/workflows/market.yml)

[2-page portfolio brief (PDF)](docs/product-intel-portfolio-brief.pdf) · [Engineering case study](docs/engineering-case-study.md) · [Research agent demo](#run-a-research-agent) · [Run locally](#run-it) · [Release checks](https://github.com/zryan0201/product-level-equity-research-platform/actions/workflows/verify.yml)

| Reviewed research universe | Frozen 2026 Q3 filing coverage | Browser verification |
| :--- | :--- | :--- |
| **768** Technology issuers searchable | **517 / 768** with reported consolidated company revenue | **3,072** research views rendered across all 768 issuers |

*Search coverage, filing coverage, and rendering coverage measure different things. None is a measure of matching accuracy. See the [validation record](docs/verification/q3-2026.json).*

## Two Ways to Compare

| Start here | What the percentage measures |
| --- | --- |
| [Ciena vs. Nokia](https://product-intel-297.netlify.app/research/CIEN?scope=company&view=compare&comparison=similarity&product=wavelogic#comparison) · **Find similar products** | A specific pair of products. Change the weights, expand the supporting passages, then decide which candidates belong on your shortlist. |
| [Robinhood vs. Interactive Brokers](https://product-intel-297.netlify.app/listing/HOOD?agent=filings&against=IBKR) · **Compare disclosures** | Overlap in the two issuers' annual reports. It does not label the companies' products as substitutes. Try [Walmart vs. Costco](https://product-intel-297.netlify.app/listing/WMT?agent=filings&against=COST) or [Palantir vs. Microsoft](https://product-intel-297.netlify.app/research/PLTR?scope=company&agent=filings&against=MSFT) next. |

![Ciena and Nokia product comparison with adjustable weights, score breakdown and source access](docs/screenshots/ProductIntel-similarity.png)

*In this capture, the same evidence produces 58% with balanced weights and 48% when technical criteria take priority. [Open a citation](docs/screenshots/product-citations.png) · [Mobile view](docs/screenshots/ProductIntel-weighted.png) · [Filing comparison](docs/screenshots/filing-overlap.png). These are browser captures, not mockups or fixed benchmark scores.*

### Coverage and limits

[December 28, 2026 checks](docs/verification/search-coverage.json) separate three questions:

- **Does search reach the right issuer?** All 7,589 symbols in the SEC feed passed the exact-symbol routing test. The snapshot has 721 matching directory entries; 6,868 other entries route to SEC listing pages. Twelve of those have unresolved or conflicting historical issuer IDs. Their current documents remain accessible, but automatic comparisons are blocked. Listings are not unique companies. This test did not download 7,589 annual reports.
- **What works outside the snapshot?** Search a listed ticker and press **Shift + Enter** for the research agent. Use **Discover online** for leads, or **Compare filings** to enter a second ticker. A matching issuer ID, recent supported annual filing and usable passages are still required. The 7,577 eligible symbols are lookup candidates, not guaranteed scores.
- **How deep is the evidence?** The 768-company snapshot includes 1,056 selectable offerings across 162 issuers. The live product search starts from [22 reviewed product identities across 14 issuers](frontend/src/lib/productSources.json), including companies outside the snapshot. Search for `Amazon S3` to try one. Neither figure measures match accuracy.

### How filing overlap works

The [filing comparison](frontend/src/lib/filingComparison.ts) checks the ticker and SEC issuer ID on each side. Optional product or business phrases filter passages locally; a missing phrase will not broaden the comparison to the entire company. The [extractor](frontend/src/lib/filingSignals.ts) selects up to eight business passages per issuer that add terms to the comparison. Activity, channel and customer tags are compared using intersection divided by union. Two supported dimensions, at least half of the chosen weight and a shared business activity are required. Different vocabulary, reporting dates and disclosure depth affect this screen. A missing score is not 0%.

**Add to brief → Export brief** keeps separate fields for selected disclosure comparisons and selected product candidates. Both retain the review log, assumptions, source excerpts, filing dates and weights. A shortlist is a user decision.

## What Updates Automatically

- **Website:** the [release workflow](.github/workflows/verify.yml) tests every push to `main`. Only a passing commit that is still the tip of `main` can advance `netlify-production` and request a Netlify build. The API is hosted separately. A successful hook request is not confirmation that the build went live.
- **SEC directory and filings:** [daily refresh](.github/workflows/market.yml) at 08:27 UTC, also available under Actions → Refresh SEC market data → Run workflow. [The importer](etl/refresh_market.py) reads the [SEC ticker/exchange directory](https://www.sec.gov/files/company_tickers_exchange.json) and the current and previous quarterly EDGAR indexes. It publishes [market.json](https://github.com/zryan0201/product-level-equity-research-platform/tree/sec-feed) separately from the app. The hosted UI checks on load and hourly while open. Look at **filings through** for the index date and **checked** for the refresh date. This is not real time.
- **Search:** try `HOOD` for [SEC research](https://product-intel-297.netlify.app/listing/HOOD), `CIEN` for [company research](https://product-intel-297.netlify.app/company/CIEN), and `PLTR` for a [product comparison](https://product-intel-297.netlify.app/research/PLTR?view=compare&offering=PLTR%3Aaip#comparison). The directory covers selected US exchanges, not OTC. Symbols can be share classes or other securities; first seen does not imply an IPO. The eight most recent selected filings link to EDGAR, with a link to the issuer's full history.
- **Financial evidence:** a new periodic filing can trigger a Company Facts refresh for an existing research issuer with matching ticker and CIK. Only eligible newer quarterly company amounts replace the displayed baseline. A 10-K link does not imply a standalone Q4 number. New filings do not automatically establish product revenue or prove a competitor relationship. The 768-issuer product research catalog, historical charts and replay metrics remain versioned separately.

### Operations

The project uses two Actions secrets: `SEC_USER_AGENT` (project name plus monitored email, sent only to SEC by the refresh job) and `NETLIFY_BUILD_HOOK` (for the production branch). Never use a `VITE_` variable for either. Failed refreshes leave the published branch unchanged. Check the Actions logs for failures; run the workflow manually after resolving them. If scheduled workflows are disabled by GitHub, re-enable them in Actions.

For a local refresh, supply `SEC_USER_AGENT` via your environment and run `python -m etl.refresh_market /tmp/market.json` from the root. Development mode uses the frozen API snapshot unless `VITE_SEC_FEED_URL` is set to a public feed URL. Production defaults to the project's public data branch. For a fork, seed your own `sec-feed` branch with the generated file and override that public URL.

## A 60-Second Walkthrough

Start with the [actual research workspace](docs/screenshots/workspace-assistant.png). The Palantir example demonstrates the critical product decision: **keep the comparison, the disclosure, and the inference separate.**

1. **Find a product.** Type `Blue Planet` and press Enter to open the exact Ciena product. A broad [WaveLogic](docs/screenshots/local-search.png) match opens Ciena when no unique offering is mapped. With the live directory loaded, the exact name `WaveLogic 6 Extreme` opens the product comparison.
2. **Inspect the comparison.** Open [Palantir AIP Chatbot Studio vs. Microsoft Foundry Agent Service](docs/screenshots/offering-comparison.png). The workspace identifies overlap in agent-building workflows, explains the differences, and does not claim the two products are proven substitutes.
3. **Verify the financial boundary.** The [Q3 filing card and local assistant](docs/screenshots/workspace-assistant.png) link to Palantir's filing and label its revenue as company-wide, not AIP revenue. [Azure's scoped disclosure](docs/screenshots/revenue-boundary.png) shows how the same UI preserves a reported lower bound rather than treating it as an exact value.

[Earlier search layout](docs/screenshots/local-home.png)

*Actual browser captures: [mobile search](docs/screenshots/mobile-home.png) · [product comparison](docs/screenshots/offering-comparison.png) · [mobile workspace](docs/screenshots/mobile-research.png) · [local assistant](docs/screenshots/workspace-assistant.png) · [saved scenarios](docs/screenshots/revenue-scenarios.png).*

## What Makes It Different

Company screeners usually compare issuers at a sector or company level. Filings usually report by segment; product pages describe individual offerings. This project connects the two without claiming that every product has a disclosed revenue line or that similar products are interchangeable.

- **Scope is part of the data model.** Company, segment, product family, and offering are distinct. Reported amounts, lower bounds, broader context, and user assumptions stay separate.
- **Similarity enters a review queue, not a conclusion.** The comparison library preserves provenance and review status. Functional overlap, historical records, and ecosystem ties do not become validated substitutes.
- **The assistant works on evidence you can inspect.** It ranks records in the browser for the selected issuer or offering, suggests what to verify, and links back to sources. No API key or generative model is required.

## Define Similarity

[Try WaveLogic 6 Extreme](https://product-intel-297.netlify.app/research/CIEN?scope=company&view=compare&comparison=similarity&product=wavelogic#comparison) → **Find similar products**. Switch between **Balanced**, **Technical** and **Deployment**, or move each slider. Expand a dimension to check the passages from each issuer. Only **Shortlist** adds a product to your selection. **Add to brief** and **Export brief** save that selection separately from the complete candidate audit, with dates, weights and the scoring method.

The [score](frontend/src/lib/similarity.ts) is a weighted mean of documented overlap, **not** a probability of competition, technical superiority or revenue exposure. Both products must already share a supported primary use. Feature and context scores are shared tags divided by distinct tags in the cited excerpts. For coherent optics, process nodes match exactly; advertised rate classes use the smaller/larger ratio after unit conversion. These are not controlled comparisons of reach or channel capacity. Storage and accelerator comparisons distinguish attributes such as versioning or federated learning. Even 100% only describes the scored mentions. Missing mentions do not prove absence. Unknown or disabled dimensions are excluded. Fewer than two supported dimensions with positive weights or less than half the total weight covered means **Not scored**. Coverage measures the weight supported on both sides, not source quality.

If an approved product page is blocked or inconclusive, the agent checks [EDGAR](frontend/server/edgar.mjs) for the exact model and issuer in 10-K, 20-F, 40-F, 6-K and 8-K filings, including EX-99 presentations. It inspects up to two eligible documents and requires the product and its use in the passage. The [reviewed fallback set](frontend/server/productEvidence.json) includes filings, a presentation, datasheets and a technical release. PDFs are **not** discovered or parsed live. [Additional reviewed quotes](frontend/server/reviewedContext.mjs) can support a dimension but cannot establish a product on their own. Document hashes cover retrieved content; manually reviewed snippets carry excerpt hashes only. Dates matter: an older document does not establish current availability.

To refresh the six approved documents from `frontend`, configure `SEC_USER_AGENT` in the environment, install `pdftotext`, and run `node scripts/build-product-evidence.mjs`. Review changes before publishing. Run `npm run test:similarity` with the dev servers and Chrome to check the desktop and mobile flows. Set `UI_BASE` for a deployed URL and `VERIFY_OUT` for screenshots.

## Product Competitor Search

[Compare Azure Blob Storage](https://product-intel-297.netlify.app/research/MSFT?scope=company&agent=products&product=blobs) or [investigate Falcon Insight XDR](https://product-intel-297.netlify.app/research/CRWD?scope=company&agent=products&product=falcon). Choose **Search web**. Each candidate shows both products, short excerpts and links to the vendors. **Add to brief → Export brief** preserves the source URLs, retrieval dates, content hashes, and the agent's activity log.

1. Start with a product in the [source inventory](frontend/src/lib/productSources.json), not a precomputed competitor pair. Check the issuer against the current listing directory and the product against its official page. If official pages fail, try filings and checked excerpts. Without a supported anchor, stop the comparison.
2. Ask [Exa's public web search](https://exa.ai/mcp) for candidate URLs using only the public product name and topic. Supplement this with vendor directory links and known product pages. A search hit alone is never evidence. If search is rate-limited, the summary identifies the official-sites-only run.
3. [Read official pages](frontend/server/webSources.mjs) on approved HTTPS origins, subject to robots rules, time and size limits. No arbitrary URL input, credentials, SEC contact or user question goes to the search provider or vendors.
4. [Compare documented uses](frontend/server/productWeb.mjs) across up to five distinct other listed issuers. Both products must pass identity and capability checks. The **inference** is overlap in a particular use, not guaranteed substitution, equivalent performance, or a product revenue estimate.

Initial coverage: endpoint security, SIEM, object storage, AI accelerators, coherent optical transport and network orchestration. These are bounded source lists, not universal coverage. Access restrictions, client-rendered pages, stale listings, and missing evidence can withhold results. For unsupported products use **Discover online** for filing-level leads. Adding a new vendor requires verifying its official origin and listing identity; expanding into a different use case also needs a capability rule and tests.

To reproduce: run `npm run test:research` in `frontend` for deterministic checks. With both local servers and Chrome running, `npm run test:web-products` exercises six live searches, the mobile layout and exports. Set `UI_BASE` to test a deployed site. Live results vary; the test requires documented pairs for at least two different starting companies.

## Discover Online

[Try Blue Planet](https://product-intel-297.netlify.app/research/CIEN?agent=online) → **Search filings**. Or open any research profile, choose **Research agent → Discover online** and ask a competitor question. Check the quoted text before adding the result to a brief. The question is included in your approved JSON export.

The filing tool queries SEC filings on demand with a scheduled excerpt index maintained by GitHub Actions as a backup. The activity log distinguishes SEC online reads from index reads. The daily job checks for new annual reports using the exchange directory and filing feed. It reuses unchanged documents for up to 14 days, follows a bounded set of peer issuers and keeps the prior index if a refresh fails. The filing, retrieval and index dates are distinct. An index older than seven days is not used.

| Evidence | What you can conclude |
| --- | --- |
| Named in filing | The starting company discussed that issuer as competition. Check whether it refers to the selected product or another business. |
| Named by peer | The other issuer mentioned the starting company in its competition discussion. This is directional evidence. |
| Shared capability | Both issuers describe a capability in their filings. This is a research lead, not proof of competition. |

The [planner](frontend/src/lib/onlineResearch.ts) ranks question terms and follows up on up to three exchange-listed issuers. If the browser already has an on-device language model available, it can choose among supported filing topics; it cannot create facts, links or peers. Otherwise term ranking runs without a model. This is scoped competitor research, not open-ended investment advice. No automatic promotion into the curated comparison library, no product revenue estimates.

### Before-and-after check

December 28, 2026: the index had 219 annual reports. One oversized report (ASML) was omitted. In a six-product replay, the old peer tool returned two leads. **Outside the existing product profiles**, discovery surfaced eight issuer-named leads, three reverse mentions and six shared-capability leads. All quoted excerpts in the six runs were checked against original filings. These are issuer-level leads, not 17 verified product substitutes or a precision benchmark.

- Ciena Blue Planet: Cisco, Nokia and Amdocs appeared in a product-specific [competition disclosure](https://www.sec.gov/Archives/edgar/data/936395/000162828026078523/cien-20261031.htm).
- NVIDIA Blackwell and Arista CloudVision: additional issuer-level competition discussions, not proof of comparable products.
- CrowdStrike Falcon, Palantir AIP and Microsoft Azure: the agent found evidence from the opposite direction or shared product capabilities.

To reproduce, start the API, install the frontend dependencies and run these commands in `frontend` with a local checkout of the `sec-feed` data branch:

~~~sh
npm run test:research
node --experimental-strip-types scripts/evaluate-discovery.mjs /path/to/sec-feed
# Optional: re-read original reports using SEC_USER_AGENT from the environment
node --experimental-strip-types scripts/evaluate-discovery.mjs /path/to/sec-feed --verify-sec
~~~

With `SEC_USER_AGENT` set in the shell before `npm run dev`, the local server can query submissions, annual reports and the EDGAR full-text search index on demand. Only tickers and short filing terms go to the server, never the full question. The app falls back to indexed sources when available. The hosted deployment uses a production Netlify secret for `SEC_USER_AGENT` and a public build switch `VITE_LIVE_DISCOVERY=true` for that mode. Do not put contact information in a browser variable.

## Run a Research Agent

**What can I say about Palantir AIP revenue, and which Microsoft product should I compare it with?** This is a useful test because the evidence answers the two halves differently.

The **local evidence assistant** ranks records already on screen. The three **catalog tasks** make additional read-only calls to the snapshot API, choose the next check from the results and record why they stopped. The decision rules run in the browser. These catalog tasks need neither a hosted LLM nor a live crawl. The separate web and filing tools run only on request.

### Try it in one minute

1. [Start both servers](#run-it). Search for `AIP` on the home page or with **Cmd/Ctrl + K**. Choose **Research agent**, then **AIP · PLTR**. The ticker `AIP` belongs to Arteris, a different result. **Shift + Enter** is the agent shortcut; an ambiguous quick search pauses for selection.
2. Select **Research brief → Run agent**. Opening the panel does not start a task. You can also [open the AIP workspace directly](http://127.0.0.1:5173/research/PLTR?offering=PLTR%3Aaip).
3. Inspect **Gaps**. Palantir reports Commercial and Government customer segments. Neither is an AIP revenue figure. Open **Sources** to see the supporting excerpts, grouped by document URL.
4. Inspect **Inferences**. The agent follows a product link from AIP Chatbot Studio to Microsoft Foundry Agent Service. **Open comparison** shows the differences; **Inspect MSFT** opens the matching catalog. A name match does not prove substitution.
5. Review **Activity log** and **Next checks**. Choose **Add to brief → Export brief** to include the complete run under `agent_review` in the JSON. Filters only affect the display. Switching tasks preserves results for this selection; changing products clears approval.

![Palantir AIP research agent showing records, a revenue gap and a Microsoft peer inference](docs/screenshots/research-agent.png)

[Mobile search: ticker or product?](docs/screenshots/agent-search-mobile.png) · [Mobile revenue audit: Ciena Blue Planet](docs/screenshots/agent-audit-mobile.png)

### How the agent decides

| Task | What the agent checks | When evidence is insufficient |
| --- | --- | --- |
| Research brief | Combines revenue and peer checks for a product. A company-only run checks consolidated revenue and shows sourced product examples. | Choose a product under **Research scope** before screening peers. A catalog-only hit such as WaveLogic 6 opens Ciena with a warning, never a substitute product. |
| Revenue audit | Requires an explicit product link. Compares period, currency, geography, customers, sales scope and XBRL dimensions. | Withholds conflicts, preserves lower bounds and labels broader reporting context. A similar filing label is a lead, not an allocation. |
| Public peers | Requires an unambiguous link to a listed issuer in the snapshot and at least two matching document URLs. Checks up to two leads in peer catalogs. | Excludes partners and quarantined records. An incomplete comparison library stops the screen. A failed read is not a finding of no competition. |

**Catalog execution limits:** seven API reads per run, ten seconds per read and a 20-second overall request budget. Stop an active run or retry an interrupted check. Matching another row from the same filing is a consistency check, not independent corroboration. Company pages and both coverage tables also offer a direct agent shortcut.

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
    G --> I["Research agent: check scope and follow peer links"]
    I --> J["Analyst review and JSON export"]
~~~

| Engineering area | Start here | What to look for |
| --- | --- | --- |
| Extraction and freshness | [Technology pipeline](pipelines/technology) · [Quarterly SEC refresh](etl/refresh_quarterly_filings.py) | Join issuer by CIK; reject year-to-date, conflicting, and post-cutoff facts; keep the filing link |
| Policy and serving | [Comparison library](app/comparison_library.py) · [Search API](app/routers/search.py) | Keep quarantined relationships auditable without letting them reappear as approved peers |
| Agent execution | [Task runner](frontend/src/lib/researchAgent.ts) · [Disclosure checks](frontend/src/lib/disclosureChecks.ts) · [Review panel](frontend/src/components/ResearchAgent.tsx) | Follow evidence across issuers, stop on uncertainty and ask for approval before including a run in the brief |
| Research and evidence UX | [Research workspace](frontend/src/pages/ResearchPage.tsx) · [Local ranking](frontend/src/lib/localResearch.ts) | Compare offerings, inspect source scope, test scenarios, and export a reproducible brief |
| Vertical prototype | [Ciena Python/Flutter pipeline](prototypes/mobile-evidence-pipeline) | Full Ciena comparison workflow; Cisco and Robinhood exercise anchor extraction, not cross-industry match accuracy |

## Data and Verification

The **2026 Q3 release** selects actual fiscal quarters ending July 1 to September 30, with filings through December 10, 2026. SEC Company Facts supplied 516 amounts; one additional quarter was verified from an [SEC-filed earnings exhibit](https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm). Missing coverage is explicit for the other 251 issuers. This update does **not** re-date older product evidence or validate new competitive relationships. [Selection rules and refresh steps](docs/research-methodology.md#quarterly-company-revenue).

The release check covers API and ETL contracts, extraction, the mobile backend, the TypeScript build and clean desktop setup on Windows, macOS and Linux. The browser sweep additionally exercised all four research views for every issuer. It did not evaluate production traffic or measure matching accuracy. See the [engineering case study](docs/engineering-case-study.md#validation-and-limitations) for evidence depth and the next evaluation milestone.

## Run It

For the **local web app**, use a current desktop browser, Python 3.11 with SQLite FTS5 and Node.js 22.12+ with npm. Git is only needed for the clone option. Use a normal, writable folder (for example `C:\src` on Windows). No Docker, Xcode, Flutter, cloud account, API key or data rebuild is needed for the included research snapshot.

**1. Get the code.** Use [Download ZIP](https://github.com/zryan0201/product-level-equity-research-platform/archive/refs/heads/main.zip) and open a terminal in the extracted folder containing `run_local.py`, or run:

~~~sh
git clone --depth 1 https://github.com/zryan0201/product-level-equity-research-platform.git
cd product-level-equity-research-platform
~~~

**2. Install and start both servers.** Pick one command. The first run downloads Python and npm dependencies into `.venv` and `frontend/node_modules`. The installer runs `npm ci`, replacing that generated dependency folder.

| Desktop | First start | Later starts |
| --- | --- | --- |
| Windows PowerShell or Command Prompt | `py -3.11 run_local.py --install` | `py -3.11 run_local.py` |
| macOS or Linux | `python3.11 run_local.py --install` | `python3.11 run_local.py` |

If your compatible interpreter is named `python` or `python3`, use that command instead. On Linux, install the matching venv package if Python reports that ensurepip is unavailable. No PowerShell activation script is needed.

**3. Use the app.** Wait for `Verified 768 companies`, then open the address printed after `ProductIntel:` (usually [127.0.0.1:5173](http://127.0.0.1:5173)). The launcher selects free loopback ports and connects the UI to that API. Search `CIEN`, then try `PLTR` and **Product comparison**. Stop both servers with **Ctrl+C**. To check the installation and exit, run the same command with `--check`. With Google Chrome installed, `--browser-test` also replays search, comparison, revenue, the assistant and mobile-width layouts.

**Snapshot vs. live sources.** A clean local start does not load the expanded listing directory or make live SEC queries by default. Use the [hosted app](https://product-intel-297.netlify.app) for the full online demo or follow [optional live setup](DEPLOY.md#optional-live-features). Agent requests can require external services. No live results or availability are guaranteed. See the [demo checklist](GETTING_ONLINE.md) to verify your setup.

### Manual development setup

The alternative below is for contributors using two terminals on macOS/Linux. Run from the repository root. The larger requirements file includes test and ETL dependencies; the launcher uses only `requirements-serve.txt`.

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

Research opens the most relevant available view: peer comparison, then named revenue, then evidence. A company without a named product opens reporting context. Explicit links take priority. The comparison library loads on demand when opened or when an agent screens peers. The local assistant ranks evidence in the browser; it does not call a hosted model.

The local development server defaults to the local API even if you omit the environment variable. If port 5173 is in use, stop the other server or specify another local port in the 5100–5199 range. API docs are at [localhost:8000/docs](http://127.0.0.1:8000/docs). The local serving demo needs no SEC re-crawl or AI credentials. An end-to-end upstream data rebuild has [separate requirements](docs/research-methodology.md#rebuilding-and-testing).

With both servers running and Google Chrome installed, run **npm run demo:screenshots** from the frontend directory. The Playwright replay validates the walkthrough and writes desktop and mobile-width browser captures to **frontend/verification/local-demo**. The mobile-width screenshot is the responsive web app, not the Flutter prototype.

To replay the agent checks from `frontend`:

~~~sh
npm run test:research        # Unit tests with snapshot fixtures
npm run test:agent-coverage  # All issuers and selectable offerings, local API required
npm run test:agent-ui        # Both servers and Chrome; desktop, mobile, stop, retry and export
npm run test:universe        # All four views on every catalog route, local servers only
npm run test:listing-search  # One public directory read, then offline routing checks
~~~

For live browser checks with Chrome, use the published site or a local instance with both the directory and server-only SEC contact configured. The site can receive the public test tickers; no login is needed. Availability and passages change over time. Set `VERIFY_OUT` to choose a screenshot folder.

~~~sh
export UI_BASE=https://product-intel-297.netlify.app
npm run test:filing-ui
npm run test:similarity
npm run test:web-products
~~~

### Agent verification

The [catalog replay](frontend/scripts/verify-agent-coverage.mjs) runs against the committed snapshot. It reuses local responses and does not refresh sources. The [browser checks](frontend/scripts/verify-agent.mjs) separately test ambiguous searches, cancellation, recovery, approval, export and mobile layouts.

| Local replay result | Interpretation |
| --- | --- |
| 768 company briefs; 1,056 product briefs across 162 issuers | Execution coverage, not a measure of financial or matching accuracy. |
| 7 named-scope results and 1 lower bound | 1,048 products lacked an explicit revenue link. For 876 of those, the agent could still show a sourced reporting breakdown. |
| 28 peer leads followed; 26 catalog names matched | These are leads for review, not 26 verified substitutes. |
| 2,177 tool calls across the product briefs | Down from 3,203 on the same local replay after skipping unnecessary library reads. This counts logical calls, not network traffic or elapsed time. |

[Open the live research workspace](https://product-intel-297.netlify.app/research/PLTR). This is a research tool, not a real-time market feed or investment recommendation.
