# Technology Full Pipeline File Index

This is the runnable data-engineering and data-science workspace for the Technology
product-intelligence product.

## Start Here

- Latest release shortcut: `CURRENT_RELEASE/`
- Release guide: `CURRENT_RELEASE/00_read_me_first/README_CURRENT_RELEASE.md`
- Integrated report: `CURRENT_RELEASE/06_reports_and_presentations/technology_pipeline_integrated_report_20260605.docx`
- Master coverage audit: `CURRENT_RELEASE/01_master_universe_and_coverage/all_technology_company_coverage_audit_768_tickers.csv`
- Merged all-data table: `CURRENT_RELEASE/02_final_all_data_by_subsector/all_8_technology_subsectors_final_all_data_888_rows.csv`
- Latest isolated product-expansion results: `technology/outputs/continuous_intelligence_v2_shadow/coverage_expansion_20260905/REPORT.md`
- Verified product working table: `technology/outputs/continuous_intelligence_v2_shadow/verified_specific_product_registry_llm_guarded.csv` (shadow only; not the current frontend release)
- Product-description enrichment and coverage gaps: `technology/outputs/continuous_intelligence_v2_shadow/description_enrichment/README.md` (official HTML/PDF evidence; no paid API)

## Main Areas

| Folder | Purpose | Retention |
| --- | --- | --- |
| `scripts/` | Reusable taxonomy, SEC, revenue, product, NLP, LLM, frontend, and audit stages | Must keep |
| `technology/master/` | Master company universe and taxonomy mappings | Must keep |
| `technology/sectors/` | Eight subsector workspaces, manual reviews, and stage outputs | Must keep |
| `technology/outputs/current_release_20260609/` | Latest clean handoff package | Must keep |
| `technology/forecasting/` | Quarterly revenue and forecasting side-task data | Must keep |
| `product_revenue_pipeline/` | Constrained product-revenue estimation supplement | Must keep |
| `data/raw/` | Central SEC, filing, official-product, and Ciena evidence cache | Must keep; do not duplicate |
| `data/processed/` | Reusable processed inputs | Must keep |
| `tests/` | Contract, granularity, frontend, and product-entity tests | Must keep |
| `notebooks/` | Debug and validation notebooks | Keep when actively used |

## Raw-Cache Layout

- `data/raw/sec/companyfacts/`: shared SEC CompanyFacts cache
- `data/raw/sec/submissions/`: shared SEC submissions cache
- `data/raw/sec/filings/`: official filing cache by ticker
- `data/raw/sec/live_numeric_filings/`: filing tables used by numeric-source backfill
- `data/raw/web/official_company_product_pages/`: official product-page evidence

`product_revenue_pipeline/data/raw/live_sec_search/` contains compatibility symlinks
to these central locations, so the supplement keeps its existing API without a
second 178 MB copy of CompanyFacts and submissions.

## Code Walkthrough

1. `scripts/icb_technology_taxonomy.py`
2. `scripts/cache_official_sec_filings.py`
3. `scripts/build_semiconductor_revenue_product_map.py`
4. `scripts/build_semiconductor_nlp_retrieval.py`
5. `scripts/build_completed_subsector_product_entity_layer.py`
6. `scripts/build_llm_revenue_reasoning_results.py`
7. `scripts/build_frontend_standard_postprocess.py`
8. `scripts/audit_completed_technology_granularity_alignment.py`
9. `scripts/audit_completed_technology_extraction_quality.py`
10. `scripts/evaluate_llm_vs_nlp_extraction_ab_test.py`

Representative submission copies remain under `CURRENT_RELEASE/08_key_pipeline_code/`.

## Cleanup Rules

Keep official evidence, manual judgments, current work outputs, current release,
source code, tests, and configuration. Do not keep `.DS_Store`, `__pycache__`,
`*.pyc`, dependency folders, scratch probes, old expanded submission packages, or
dated output folders whose contents are already preserved in the current release.
