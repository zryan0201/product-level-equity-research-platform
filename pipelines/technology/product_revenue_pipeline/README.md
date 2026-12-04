# Product Revenue Intelligence Pipeline

## Accuracy-First v2 Shadow Layer

The current upgrade is a non-destructive shadow pipeline across all eight completed Technology subsectors. It uses the LLM-guarded specific-product registry as product truth, resolves one canonical row per ticker, maps products to company-specific reported revenue lanes, aligns annual lane disclosures to rolling four-quarter company revenue, and produces backtested four-quarter company forecasts.

Run it from the project root:

```bash
python3 scripts/build_product_revenue_intelligence_v2.py
```

Run it as the final optional stage of the continuous filing and product refresh pipeline:

```bash
python3 scripts/build_continuous_intelligence_v2.py \
  --run-product-revenue-intelligence-v2
```

Use `--skip-llm` with the standalone command, or `--skip-product-revenue-llm` with the continuous command, for deterministic offline runs. The LLM path uses a closed set: it may select only a revenue lane already supplied for that company, or return null. A second independent verifier must confirm a new mapping before it becomes eligible for numeric processing.

The default v2 output directory is:

`technology/outputs/product_revenue_intelligence_v2_shadow/`

Key files:

- `product_revenue_estimates.csv`: safe core display. It does not show a product revenue number unless the number is directly reported or independently estimated from sourced market-share/market-size or units/ASP evidence.
- `product_revenue_allocation_scenarios.csv`: directional segment-to-product allocation scenarios with low/mid/high values and an explicit unallocated residual.
- `company_revenue_forecasts.csv`: four-quarter forecasts for companies that pass source, continuity, leakage, and backtest thresholds.
- `product_revenue_forecasts.csv`: core product forecasts only. It remains empty when no safe product-level numeric anchor exists.
- `product_revenue_forecast_scenarios.csv`: directional product forecast scenarios kept separate from core truth.
- `human_exception_review_queue.csv`: only high-impact mapping exceptions that affect a selected numeric lane.
- `machine_research_queue.csv`: source acquisition and lower-priority evidence work intended for automation.
- `contract_audit.csv`: required and target quality checks.

### Core versus scenario numbers

The v2 layer intentionally does not convert product-text relevance into product revenue. At present, companies usually disclose segment or business-line revenue rather than exact SKU revenue. Those allocations are useful analytical scenarios, but they are not reported product revenue and therefore stay out of the core product table.

Only these methods may enter the core numeric product layer:

- `direct_reported_product_revenue`
- `market_share_x_market_size`
- `unit_x_asp`

Every core number requires a source URL, a low/mid/high interval, and reconciliation against its parent lane or company revenue. Text-only evidence can never produce a numeric estimate.

### Updating for new filings and products

The continuous pipeline hashes SEC filings and official product-page evidence. Unchanged evidence reuses cached decisions. New or changed evidence is re-extracted, passed through identity and ownership guards, and then processed by the product-revenue mapping stage. This allows new filings and new products to enter incrementally without re-reviewing the full universe.

Human review is reserved for high-impact ambiguous mappings. Confirmed decisions become reusable deterministic evidence on later runs; uncertain numeric-source gaps remain machine-research tasks until official data is found.

## Legacy v1 Prototype

The sections below document the original four-hardware-subsector prototype retained for reproducibility. Its `official_segment_allocated` method used product-evidence weights and must not be used as core product revenue. Use the v2 shadow outputs above for current analysis and frontend development.

This is a supplement to the existing Technology pipeline. It does not replace the existing subsector classification, product mapping, or comparable-company layers.

## What It Does

The pipeline estimates product-level or product-family-level revenue where possible.

It creates:

- `data/output/product_revenue_estimates.csv`
- `data/output/manual_review_queue.csv`
- `data/output/validation_report.csv`
- `data/output/run_summary.json`

Each output row explains:

- the product or product family
- the revenue anchor used
- whether the number is direct or estimated
- the estimation method
- the source notes
- the confidence score
- validation status
- whether manual review is needed

## What It Does Not Do

This pipeline does not claim that every product revenue number is directly disclosed.

If product-level revenue is not reported, it generates constrained estimates only when there is a numeric revenue anchor such as segment revenue. If there is only textual product evidence, the pipeline does not invent a number. It creates a `textual_prior_only` row and sends it to manual review.

## Current Scope

The current version runs across the four completed Technology Hardware subsectors:

- `10102010` Semiconductors
- `10102015` Electronic Components
- `10102020` Production Technology Equipment
- `10102030` Computer Hardware

It supports:

- annual fiscal-year estimates
- USD revenue
- source-backed companies from the completed subsector pipelines
- `direct_reported`
- `official_segment_allocated`
- `textual_prior_only`
- confidence scoring
- validation report
- manual review queue

The original 10-company test universe is still available through `--tickers`:

`NVDA, AMD, INTC, AVGO, QCOM, TXN, ADI, MPWR, ON, NXPI`

## Input Files

Required files live under `data/input/`:

- `company_master.csv`
- `product_evidence.csv`
- `manual_revenue_sources.csv`
- `external_market_data.csv`

Inputs can be bootstrapped from the existing four completed `final_all_data` tables:

```bash
PYTHONPATH=src python -m product_revenue.bootstrap_existing_inputs --fiscal-year 2025
```

For a small debug run:

```bash
PYTHONPATH=src python -m product_revenue.bootstrap_existing_inputs \
  --fiscal-year 2025 \
  --tickers NVDA,AMD,INTC,AVGO,QCOM,TXN,ADI,MPWR,ON,NXPI
```

## Run

From this folder:

```bash
PYTHONPATH=src python -m product_revenue.pipeline \
  --company-master data/input/company_master.csv \
  --product-evidence data/input/product_evidence.csv \
  --manual-sources data/input/manual_revenue_sources.csv \
  --external-market-data data/input/external_market_data.csv \
  --fiscal-year 2025 \
  --output-dir data/output
```

## Estimation Methods

`direct_reported` means product or product-family revenue was directly matched to a numeric revenue anchor.

`official_segment_allocated` means a reported segment or business-line revenue number exists, but product-level revenue does not. The pipeline allocates segment revenue across products in that segment using product evidence strength.

`textual_prior_only` means the company has product evidence, but no numeric revenue anchor. No product revenue estimate is created.

## Confidence Logic

Base confidence:

- `direct_reported`: 0.95
- `official_segment_allocated`: 0.75
- `market_share_x_market_size`: 0.65
- `unit_x_asp`: 0.65
- `textual_prior_only`: 0.25

The score is adjusted using source type, evidence count, evidence strength, validation failures, and uncertain revenue-anchor classification.

Labels:

- `high`: >= 0.80
- `medium`: >= 0.60
- `low`: >= 0.40
- `needs_more_research`: < 0.40

## Validation Rules

- Product revenue cannot exceed company total revenue by more than 5%.
- Product revenue allocated within a segment should reconcile to segment revenue.
- Product revenue cannot be negative.
- Text-only evidence cannot produce a numeric estimate.

## Manual Review Queue

Rows enter `manual_review_queue.csv` when:

- confidence is low or needs more research
- validation status is warning or fail
- the method is text-only
- the segment-to-product mapping needs confirmation

## Known Limitations

This version uses the existing source-backed final subsector data as its input source. It does not yet perform a fresh full SEC filing text extraction pass.

Some revenue sources overlap at company level, especially when one source is a parent segment and another is a sub-segment. These cases are intentionally flagged by validation/manual review instead of hidden.
