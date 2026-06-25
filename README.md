# Product-Level Equity Intelligence — Serving Backend

Serving layer (Step 1 of the product roadmap): normalized SQLite database +
FastAPI, built from `Technology Full Pipeline/technology/outputs/current_release_20260609`.

## Layout

```
app_backend/
├── etl/
│   ├── schema.sql          # normalized serving schema (9 tables + FTS5 index)
│   ├── parsers.py          # parsers for the 210-col wide-table string formats
│   └── build_database.py   # ETL entry point
├── app/
│   ├── main.py             # FastAPI app (run with uvicorn)
│   ├── db.py               # read-only SQLite connection
│   └── routers/
│       ├── search.py       # GET /search
│       ├── companies.py    # GET /companies/{ticker}[/products|/peers|/comparables|/evidence]
│       └── subsectors.py   # GET /subsectors, /subsectors/{code}/companies
├── tests/test_api.py       # 15 smoke tests
├── product_intel.db        # built database (regenerate any time)
└── requirements.txt
```

## Quick start

```bash
cd app_backend
pip install -r requirements.txt
python3 -m etl.build_database        # rebuild DB from the release folder
uvicorn app.main:app --reload        # http://127.0.0.1:8000/docs
python3 -m pytest tests/ -q          # smoke tests
```

## Data model

| Table | Rows | Grain |
| --- | --- | --- |
| companies | 768 | one per ticker (primary-subsector row wins) |
| listings | 888 | ticker x subsector product lane (cross-lane preserved) |
| products | 14,240 | product entity / named product, with granularity tier |
| revenue_sources | 2,342 | top-3 revenue sources per listing, % + USD when disclosed |
| peers | 4,479 | company peer (nlp / human, tiered, with analyst notes) |
| product_matches | 14,235 | product→product comparable (lane + entity level, scored) |
| evidence | 7,073 | url / local cache path / snippet, keyed by context |
| tags | 8,967 | technology / deployment / use-case tags |
| search_index | FTS5 | full-text over companies + product entities |

## API summary

- `GET /health` — row counts sanity check
- `GET /search?q=&kind=company|product` — FTS with ticker exact-match boost
- `GET /companies/{ticker}` — profile + lanes + revenue + tags (company page payload)
- `GET /companies/{ticker}/products?granularity=` — product map payload
- `GET /companies/{ticker}/peers?source=human|nlp` — peer list with notes
- `GET /companies/{ticker}/comparables?level=entity&min_score=0.8` — comparable products
- `GET /companies/{ticker}/evidence` — evidence viewer payload (incl. derived SEC EDGAR URL)
- `GET /subsectors`, `GET /subsectors/{code}/companies` — Company Explorer

## Product name correction layer

`etl/product_classifier.py` assigns a corrected `name_class` to every product,
because the pipeline's granularity tiers over-credited generic strings
(24.8% of entities labeled named-product/SKU are actually categories):

| name_class | meaning | count (entities) |
| --- | --- | --- |
| specific_product | model/SKU: GB200, L40S, 6500 | 1,792 |
| named_product_line | brand: GeForce, CUDA, Agentforce | 3,786 |
| product_category | generic: optical modules, CRM software | 6,636 |
| needs_review | extraction artifacts / ambiguous | 1,381 |

Exposed via `/companies/{t}/products?name_class=` and
`/search?exclude_categories=true`. Suspect rows:
`reports/product_name_class_audit.csv`.

## Manual flagship-product backfill

`data/manual_product_backfill.csv` (68 products, 31 companies) fills the
flagship-brand gap for top market-cap companies the pipeline only covered with
generic categories (INTC, CRM, ADBE, CIEN, AMAT, PLTR, ANET, STX, WDC, SONY,
CRWD, FTNT, NXPI, STM32 ...). Applied automatically during
`etl.build_database`; rows are tagged `source='manual_backfill'`,
`confidence=medium_manual_curated`, with official product-page URLs stored as
evidence. URLs are curated by hand and still need a link-check pass.
Companies whose business is honestly category-level (connectors, foundry,
IT services: APH, TEL, UMC, ACN ...) were deliberately left as categories.

## Product-page extraction pipeline (scale-out)

`etl/product_page_pipeline.py` automates the backfill for the remaining
branded companies (77 candidates ≥ $5B still have <3 branded products):

1. `python3 -m etl.product_page_pipeline candidates` → `data/crawl_candidates.csv`
2. fill `product_page_url` per company, run `... extract` **on your own machine**
   (polite crawler: custom UA, 2s delay) → mines headings/nav links, pre-classifies
   with the same heuristics → `data/product_extraction_review.csv`
3. human review (`keep=yes`), then `... merge` → `data/auto_product_backfill.csv`,
   applied automatically on every DB rebuild (confidence=`low_auto_extracted`).

## Derived data added during build

- `revenue_sources.share_of_disclosed_pct` — share of the *disclosed top-3 sum*
  when ≥2 sources have numeric USD revenue (196 rows). Deliberately stored
  separately from disclosed `percent`; never presented as total-revenue share.
- SEC EDGAR evidence URLs derived from cached-filing paths (+1,533 rows):
  all 768 companies now have ≥1 public evidence URL (was 591).
- `listings.revenue_percent_flag='percent_sum_gt_110'` on the 22 inconsistent listings.

## AI insight layer

- `etl/insight_engine.py` — deterministic composer: revenue concentration,
  product franchises, validated peer set, closest product matchup, plus honest
  caveats (manual curation, model-only peers, review queue, low quality score).
  Generated for all 768 companies on every build; every bullet carries a
  `basis` field naming the DB source. Zero cost, fully reproducible.
- `etl/llm_enrich_insights.py` — optional polish via OpenAI (reads
  `OPENAI_API_KEY`/`OPENAI_MODEL` from `.env` here or in
  `../Technology Full Pipeline/.env`). Strict rules: rewrite only, no new
  facts, JSON schema enforced, deterministic insight kept on any failure.
  Run on your own machine (outbound API calls are blocked in the sandbox):
  `python3 -m etl.llm_enrich_insights --limit 20`
- Served at `GET /companies/{ticker}/insight`.

## Company galaxy graph (backend for the frontend galaxy view)

`GET /graph` returns nodes + weighted edges for force-directed rendering:
ego mode (`?ticker=NVDA&depth=1`), subsector cluster (`?subsector=10102010`),
or whole-universe top edges. Edge strength fuses peer tiers (human > nlp)
with entity-level product-match scores/counts; nodes carry market cap (size),
subsector (color), and revenue YoY (halo) hints. Rendering layer comes with
the frontend (D3/Cytoscape recommended over Flutter-native graph libs).

## Growth layer (product/segment growth feature)

Built from the forecasting side-task quarterly data
(`etl/build_growth.py`, runs on every DB rebuild):

- `revenue_quarterly` — ~10,900 quarterly totals across **both** Technology
  sectors (Hardware 101020 + Software & Computer Services 101010)
- `segment_revenue` — 2,127 segment/product revenue observations (Hardware
  forecasting package; segment-level detail for Software is a later add)
- `growth_metrics` — 738 company (630 quarterly-TTM + 108 annual-basis) + 223
  segment/product/end-market series: TTM (or annual) YoY, 3y CAGR, and a
  damped-trend baseline forecast (`forecast_next_yoy_pct`, method-labeled,
  with an explicit disclaimer)
- `revenue_quarterly` quarterly series + `revenue_annual` annual series feed the
  two metric paths

Coverage was extended from Hardware-only to **all of Technology** by pulling
revenue straight from SEC's XBRL `companyconcept` API
(`data/sec_ext/extracted_*.csv`, merged in `build_growth`). Two passes:

1. **Quarterly-TTM** (`damped_trend_baseline_v1`, `load_sec_extension`): us-gaap
   tag fallback `RevenueFromContractWithCustomerExcludingAssessedTax` →
   `Revenues` → `...IncludingAssessedTax`; `units.USD` frame-tagged
   `CY####Q#` periods, Q4 derived from the annual frame when Q1-Q3 exist.
2. **Annual-basis fallback** (`annual_yoy_cagr_baseline_v1`,
   `load_annual_series`): for companies that disclose only annual revenue —
   chiefly foreign 20-F filers under the **`ifrs-full/Revenue`** taxonomy
   (SAP, Infosys, Grab, Globant, Klarna, Check Point, NICE …) plus a few recent
   IPOs. Annual `CY####` frames are kept in the filer's reporting currency
   (EUR/INR/BRL/ZAR/…); YoY and CAGR are ratios so currency-agnostic, and the
   `unit` field records the currency. Quality capped at `fair` (coarser than
   TTM). Applied only when no quarterly metric exists, so it never overrides
   richer quarterly data.

Data hygiene: percent-as-amount rows dropped via company-revenue scale
validation (2%-125% share window, auto 1x/1e3/1e6 multiplier detection);
unit-switch artifacts (>10x consecutive-year jumps) dropped; mixed-source
quarters (yfinance/stockanalysis backfill) flagged. Two further QA guards added
this pass, neither of which fabricates or hides data:

- **Isolated-spike guard** (`_isolated_spike_mask`): a single period that exceeds
  20x *both* its neighbours (spikes up then falls right back) is excluded from
  the trend computation — these are non-recurring items mis-tagged under a
  revenue concept (e.g. VHC's ~$302M one-off vs its usual ~$10K quarters) or a
  single-period unit typo. The raw value stays in `revenue_quarterly`; only the
  metric ignores it. First/last points are never touched, so sustained
  hyper-growth (e.g. ASTS) and a large latest quarter are safe.
- **Low-base flag** (`low_base_flag`): set when the prior period is <5% of the
  latest, so the percentage is a near-zero-base artifact (a micro-cap going from
  ~$5K to ~$160K reads as "+3140%"). The number is reported truthfully but
  flagged; `GET /growth/leaders` excludes flagged rows by default
  (`include_low_base=true` to opt in) so the ranking isn't dominated by them.

Endpoints: `GET /companies/{t}/growth[?include_history=true]`,
`GET /growth/leaders[?include_low_base=…]`. Companies with no SEC XBRL revenue
concept at all (us-gaap *or* ifrs-full) honestly return `covered: false` rather
than fabricated numbers.

**Coverage status (complete):** the growth layer spans all of Technology —
**658/677 in-scope Technology companies** (738 incl. out-of-scope) now have a
company-level growth metric, up from 321 Hardware-only. The remaining **19
in-scope companies** genuinely have **no SEC XBRL revenue concept at all**
(neither us-gaap nor ifrs-full) — tiny shells / very recent micro-cap IPOs
(QNC, STNE, BTQ, KNRX, …); they honestly return `covered: false` instead of
fabricated numbers. The earlier "144-company gap" was mostly recoverable and
was recovered: ~108 companies were added via the annual-basis pass (63 already
had annual us-gaap frames on disk that the quarterly-only rule had dropped; ~45
foreign IFRS filers were fetched from the `ifrs-full` taxonomy). Hardware
subsectors remain effectively complete (Semiconductors 94/96, Electronic
Components 101/101, Computer Hardware 67/68).

## Adjudications (data/  — applied automatically on build)

- `revenue_percent_adjudication.csv` — resolves all 22 percent-sum>110
  listings. Root causes: mixed disclosure axes (segment vs product/service vs
  customer-share), parent/child double counting, non-revenue metrics (EBIT %,
  unit volume, cost items) parsed as percents. 37 source rows excluded with
  reasons; originals kept in `percent_original`. Post-adjudication anomalies: **0**
  (4 listings — TEL, KOPN among them — are wholly unreliable and flagged
  `percent_excluded_unreliable` instead of pretending to have numbers).
- `company_branding_profile.csv` — 43 companies marked `category_native`
  (connectors, foundry, EMS, distributors, IT services, data centers,
  licensing) or `single_product` (platform IS the product), with rationale.
  These are *correctly* covered at category level and no longer count as gaps.
- Flagship gap list after wave-2 curation (145 backfill products total):
  **0 remaining candidates ≥ $5B market cap.**

## Accuracy audit

`python3 -m etl.audit_accuracy` → `reports/audit_accuracy.md`. Highlights:

- referential integrity clean (0 bad peer refs; 9/14,235 matches point outside universe)
- 22 listings have revenue percents summing > 110 (`reports/revenue_percent_anomalies.csv`)
- 326/888 listings have a complete numeric revenue split
- evidence: 591/768 companies have ≥1 public URL; 756/768 have a derived EDGAR link
- known-product spot check 12/19: INTC (Xeon/Core), CRM (Salesforce/Tableau/Slack),
  ADBE (Photoshop/Acrobat) flagship products are missing — top data backlog item

## Known data caveats (carried over from the pipeline, not introduced here)

1. ~45% of revenue sources lack a numeric percent (`percent IS NULL`).
2. Evidence `local_path` rows point to the local pipeline cache, not public URLs;
   `sec_filing_url` on companies is derived as a public EDGAR fallback.
3. CIEN/INTC/CRM/ADBE lack flagship product entities (see audit §8) — the
   old Ciena MVP detail was never merged, and segment-only extraction missed
   brand products for several mega-caps.
4. 221 listings still carry high/critical `smart_review_priority`.
5. 'NA' (Nano Labs) ticker requires `keep_default_na=False` when reading the CSV.

## Next steps (roadmap)

1. ~~Flutter vertical slice~~ done: `../capstone_app_building` (search →
   company page → product map).
2. Fill revenue-percent gaps; fix the 22 percent-sum anomalies; re-extract
   flagship products for INTC/CRM/ADBE/CIEN; resolve review queue.
3. Embedding index for natural-language search; AI insight endpoints.
