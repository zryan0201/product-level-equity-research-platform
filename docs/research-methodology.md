# Research Methodology

## Why We Designed It This Way

**Help readers distinguish the evidence from the conclusion.** The original Ciena case exposed three common errors: a source URL can resolve to a generic error page, a filing can discuss many products without describing any one of them well, and a segment revenue figure says little about the sales of an individual product. These failures drove the source checks, scoped feature extraction, and separate revenue fields.

## From Documents to Research

| Step | What the pipeline does | What it does not claim |
| --- | --- | --- |
| Establish scope | Map companies to a standard Technology universe (ICB in the main release). The mobile prototype can route from SEC SIC and other configured standards to a specialized profile or generic fallback. | Same industry code does not prove competition. |
| Retrieve and normalize | Read issuer evidence and SEC filing data; separate company, segment, product, comparables and sources into inspectable records. Use specific product names only when the evidence supports them. | A named product does not automatically have a reportable product-level revenue line. |
| Build relationships | Use NLP and rules for candidate retrieval, preserve curated and historical labels, and track evidence on both sides. The Ciena prototype uses technology, context, use case, product lane and family overlap. | Similarity scores are not probabilities, market shares, or proof of substitution. |
| Establish financial scope | Record reporting period, units and disclosure scope. Keep exact disclosures, lower bounds, segment context and user assumptions separate. | No allocation from total or segment revenue without a disclosed or separately justified bridge. |
| Serve and verify | Publish normalized snapshots through read-only FastAPI/SQLite. The UI shows evidence status, missing information, comparable scope and exportable research. The SQLite ETL stages a complete, checked snapshot before replacing an existing one. | Old snapshots do not establish current listings, prices or comparability. |

In the PLTR walkthrough, AIP Chatbot Studio and Microsoft Foundry Agent Service share part of a workflow. The evidence supports partial functional overlap. It does not establish a replacement relationship or revenue comparable at that scope.

In the Ciena proof of concept, the FY2025 Form 10-K disclosed four operating segments whose amounts reconcile to $4.769507 billion. That is a company-level figure for a specified fiscal year. It is not a WaveLogic revenue estimate. The audited comparison run evaluated 42 pairs and retained 14 for review. No accuracy percentage is implied.

## Quarterly Company Revenue

The quarterly layer is a separate, versioned release rather than a replacement for historical revenue or product records. The refresh checks the SQLite issuer registry by SEC CIK and extracts consolidated single-quarter revenue from standard US GAAP and IFRS tags in [SEC Company Facts](https://www.sec.gov/search-filings/edgar-application-programming-interfaces). It requires a fiscal period of 75–105 days ending inside the chosen calendar quarter and a filing available by the specified cutoff. It rejects annual or year-to-date totals, never converts currencies, and holds out conflicting top-ranked facts. When structured facts omit a quarter, a separately reviewed SEC earnings exhibit can supply an explicitly reported period and amount; the source and method travel with the record. The [reviewed exhibit inventory](../data/quarterly_filing_exhibits.json) is additive and cannot overwrite a structured fact.

The current release is bundled in [data/quarterly_filings.json](../data/quarterly_filings.json). Check `/quarterly-updates` for coverage, or `/companies/{ticker}/quarterly-update` for a dated amount or a reason it is missing. For a new release, set `SEC_USER_AGENT` to your organization and contact email per [SEC fair access](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data), then run from the repository root:

```sh
python -m etl.refresh_quarterly_filings --quarter 2026Q3 --as-of 2026-12-10
```

The live refresh is throttled and refuses to publish after an SEC access restriction or too many source failures. Local demos and CI use the bundled snapshot and do not contact EDGAR. To apply reviewed exhibits to the same issuer registry, quarter, and cutoff without re-fetching all Company Facts, pass `--base-snapshot data/quarterly_filings.json`.

The **local evidence assistant** normalizes common English and Chinese query terms and ranks only evidence already present for the selected company or offering. It returns evidence records, gaps and source links, not generated text, confidence probabilities, investment recommendations or a search of the whole web.

## Rebuilding and Testing

- **Serving API:** From the root, run python -m pytest tests -q. The packaged database and versioned evidence snapshots are sufficient for local serving and contract tests.
- **Technology extraction:** Source, configuration and tests are under [pipelines/technology](../pipelines/technology). Some integration tests use the original release data and caches. The repository intentionally excludes raw crawls, credentials, oversized release folders and local job history.
- **Serving ETL:** Use python -m etl.build_database --release-dir /path/to/current_release --out /path/to/product_intel.db. A complete rebuild also uses the sibling Technology workspace for forecasting inputs. Use a separate output path for iteration.
- **Web UI:** From [frontend](../frontend), run npm run typecheck, npm run test:research and npm run build. The scenario and comparison screens distinguish deterministic calculations from analyst conclusions.
- **Mobile proof of concept:** Use the [prototype's instructions](../prototypes/mobile-evidence-pipeline). Its regression suite runs without a crawl; its full workflow needs official sources or a local fetch cache.

The audit rebuilt the serving database from the 888-row Technology release
table and generated a separate test snapshot. It did not replace the hosted
dataset. The segment-market stage reported 16 sum-check exceptions out of 1,817
checks. The API now holds these periods out of the market revenue mix and
history, and reports the affected period ends without altering the stored
source rows. Unmatched currency or missing company totals do not become company
revenue shares: the UI labels those percentages as shares of listed segments.
TTM requires four consecutive quarters with the same displayed segment scope and
currency; otherwise the mix uses the latest usable quarter.

Comparison routes also fail closed when the policy snapshot is unavailable.
The company profile can still load, but the API does not restore quarantined
legacy relationships as default peers, comparables, or graph edges.

For a browser walkthrough, install Playwright separately and run the
verification scripts in the frontend directory with Chrome. They default to
Vite on port 5175 and the API on port 8011. The comparison and scenario scripts
test filtering, saved views, exports, and small screens. The universe script
checks the four research tabs across every ticker in the committed database.

The release sweep passed for all 768 tickers (3,072 research views and 3,840 API
checks). That is functional coverage, not evidence coverage. The snapshot
included named offerings for 162 companies, four editorial profiles, and
named-revenue references for six companies. The reference figures are tied to
this snapshot and will change as the catalog grows.

## Next Evaluation

Create an analyst-labeled benchmark across optical networking and another vertical. Score product identity, correct comparison relationships, evidence attribution, and revenue scope independently. Report precision and abstention on a held-out set before we claim cross-industry accuracy.
