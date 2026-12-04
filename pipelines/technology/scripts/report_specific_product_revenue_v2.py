"""Render the measured release report and execute its compact audit notebook."""

from collections import Counter
from pathlib import Path
import argparse
import json

import nbformat as nbf
from nbclient import NotebookClient

from continuous_intelligence_common import BASE_DIR, read_csv, read_json
from build_specific_product_revenue_v2 import DEFAULT_REVENUE


def build(output, execute=True):
    summary = read_json(output / "before_after_summary.json")
    audit = read_json(output / "independent_audit_summary.json")
    tests = read_json(output / "regression_test_results.json")
    if audit.get("status") != "pass" or tests.get("status") != "pass":
        raise ValueError("Audit and regression suites must pass before writing the report")
    rows = read_csv(output / "product_revenue_observations_with_scope.csv")
    active_rows = [r for r in rows if r["company_scope_status"] == "current_subsector_validated"]
    reference_rows = [r for r in rows if r["company_scope_status"] != "current_subsector_validated"]
    decisions = Counter(r["decision"] for r in read_csv(output / "scope_discovery_candidates.csv"))
    change = summary["observations_after"] - summary["observations_before"]
    report = f"""# Specific Product Revenue: Verified Improvement Report

Snapshot: {summary['generated_at']}. Status: additive shadow release, not production publication.

## Result

| Comparable metric | Before | After |
| --- | ---: | ---: |
| Official named-scope/period observations | {summary['observations_before']} | {summary['observations_after']} |
| Companies with such observations | {summary['companies_before']} | {summary['companies_after']} |
| Distinct named reporting scopes | {summary['scopes_before']} | {summary['scopes_after']} |
| Existing strict product IDs linked | 3 | {summary['strict_product_ids_linked_after']} |
| Specific-model global total revenue observations | 0 | 0 |
| Independently sourced units/net-ASP estimates | 0 | {summary['realized_metric_estimates']} |

There are {change} additional observations ({change/summary['observations_before']:.1%} increase;
{summary['observations_after']/summary['observations_before']:.2f} times the previous count).
All {summary['observations_before']} original observations remain unchanged by scope, dates, geography, customer scope and amount.
This is greater **evidence coverage**, not a measured {change/summary['observations_before']:.1%} improvement in accuracy.

Of the {summary['companies_after']} companies, {summary['current_subsector_validated_company_count']} retain current-subsector validation. VTIX retains its human-reviewed
`reclassify_out_of_current_subsector` status; there are {len(reference_rows)} reference observations. Those records
do not silently expand the active technology universe. The active validated cohort has {len(active_rows)} observations.

Grain is company + named reporting scope + period + geography + customer population.
Afterward there are {summary['period_types_after'].get('FY',0)} annual and {summary['period_types_after'].get('Q',0)} quarterly observations. These are not {len(rows)} products,
not {len(rows)} independent primary documents, and not a complete quarterly history.

## What Changed in Code

1. `scripts/build_specific_product_revenue_v2.py` orchestrates the new, isolated release.
   It scans the 768-company canonical universe and existing dimensional evidence, loads the strict
   and legacy product catalogs, refreshes bounded SEC metadata, reuses issuer/accession-matched
   local filings, and downloads only missing bounded official sources. Successful source bytes are
   content-hashed. SEC metadata is cached for 24 hours. Recent 403/429 responses pause that host.
2. `product_revenue_pipeline/src/product_revenue/revenue_discovery.py` separates exact,
   ticker-scoped strict-product matches from generic categories and legacy-only suggestions.
   There are {summary['cached_reporting_label_candidates']} distinct issuer/reporting-label candidates;
   only {decisions.get('auto_named_scope_pending_source_replay', 0)} new strict-registry label was automatically
   nominated in this run. Additional name/grain rules were explicitly configured;
   their config contains no revenue numbers. Do not describe this as fully autonomous discovery.
3. `specific_product_revenue_evidence.py` now optionally replays comparative quarters as well
   as years. It preserves actual XBRL context dates, USD scaling, issuer CIK, axis/member and quote.
   Six-/nine-month YTD facts are not mislabeled as quarters. An explicit earnings-results heading
   can supply local period context; outlook sections cannot. 'Surpassed' revenue remains a lower bound.
4. `realized_metric_evidence.py` connects the previously empty units/net-ASP template to a
   source-validation and arithmetic gate. It checks immutable cached official bytes, exact quotes,
   explicit product/period/geography, actual units sold and realized net prices. It rejects list prices,
   capacity, forecasts, unsupported bounds and user-supplied trust flags. There are still zero real input pairs.
5. `scripts/audit_specific_product_revenue_v2.py` replays every output source, verifies eight
   source-inspected reference cases, reproduces the old 43-row result in isolation, reruns the new
   extraction with identical cached inputs and checks protected files and backend regressions.

No LLM/paid API calls were made. No equal-weight or text-importance revenue allocation was used.

## Concrete Additions

| Named scope | Period | Official amount | Interpretation |
| --- | --- | --- | --- |
| Backblaze B2 Cloud Storage | FY 2025 | USD 79.897m | Branded service revenue from annual filing |
| Backblaze B2 Cloud Storage | Q1 2026 | USD 22.428m | Same named service, quarterly filing |
| Backblaze B2 Cloud Storage | Q2 2026 | USD 26.6m | Rounded earnings-release disclosure, not exact to dollars |
| AutoCAD and AutoCAD LT | FY ended January 31, 2026 | USD 1.787bn | Combined portfolio, never revenue for either product alone |
| Smith Micro CommSuite | FY 2025 | USD 3.100m | Product-family revenue, not its year-over-year increase |
| Microsoft Azure | FY 2025 | Greater than USD 75bn | Lower bound only; point estimate remains empty |

Every output row retains a source URL, quote, source hash, reporting period, grain and method.
For source documents, inspect the observation's `source_path` and `source_sha256`.

## Validation

- {audit['source_observations_replayed']} observations passed raw-source replay.
- {len(audit['checks'])} independent audit checks and 12 extraction contract checks passed.
- {tests['test_count']} tests passed across pipeline, revenue and backend suites.
- {audit['protected_production_files']} production/release/contract files and {audit['protected_additional_files']} additional
  preexisting ledger/input files are unchanged. File counts refer to the two manifests, not new output files.
- The old builder still reproduces its 43 observations. Cached rerun equality is checked separately from timestamps.
- Eight fixed reference cases pass. These are agent-inspected regression fixtures, **not an independent blind
  accuracy study**. Population precision/recall and forecast accuracy are not established by these checks.

## Remaining Gaps and Next Work

1. **Specific SKU revenue remains the main gap.** Both model-specific observations are still partial
   geography/customer disclosures. A family, suite, platform or bundle total must not flow into every child SKU.
2. **Entity linkage is sparse.** Only 4/981 existing strict product IDs link to same-name revenue scopes;
   the other 977 need more evidence or a separately verified identity relationship. New reporting-scope IDs
   are usable on their own but are not silently promoted into the stricter product registry.
3. **Coverage remains selective.** All 768 companies are accounted for in the coverage table, but only 10
   have observations in this narrow supplement. Most unfilled fields mean unresolved, not zero or proven non-disclosure.
4. **Source access is incomplete.** Ten companies' SEC submission metadata were refreshed. SEC filing-body
   requests returned 403 and Autodesk IR timed out. Existing cached filings and accessible Backblaze/Microsoft
   official IR pages were used. No restriction was bypassed. Newly discovered IR links remain candidates until parsed.
5. **Automatic discovery is partial.** The pipeline can detect new SEC accessions, propose exact product matches
   and generate a follow-up queue, but novel source formats and non-exact scope labels still require rules/evidence.
   It is a rerunnable command, not an installed scheduler. IR index pages are cached; refresh their discovery
   cache deliberately or use a new output version when checking a later reporting cycle.
6. **No new forecasts or production publication.** Real units/net-ASP inputs and calibrated uncertainty are absent.
   Build sufficiently long same-scope histories, retain release-date/restatement versions, and measure backtests
   before forecasting. Do not train directly on an as-reported/current mixture of these rows.

Priority: expand exact named-family disclosures and identity coverage, then obtain defensible realized-metric
pairs for selected high-value products; only then publish a product-revenue view with explicit grain and uncertainty.

## Deliverables

- `product_revenue_observations_with_scope.csv`: recommended enriched numeric evidence table.
- `product_revenue_drilldown.json`: company -> named scope -> observations and existing product links.
- `company_revenue_coverage.csv`: all 768 companies, explicit unresolved and human scope status.
- `scope_discovery_candidates.csv` / `official_source_discovery_queue.csv`: machine follow-up queues.
- `source_fact_versions.csv`: filing-specific numeric candidates, not an approved product dataset.
- `realized_metric_revenue_estimates.csv`: empty by design until validated real inputs arrive.
- `independent_audit_summary.json`, `regression_test_results.json`, `source_replay_audit.csv`: validation evidence.
- `revenue_v2_audit.ipynb`: executed companion notebook; `README.md`: reproducible commands.
"""
    (output / "REPORT.md").write_text(report)
    readme = """# Named Product Revenue V2: Shadow Supplement

Start with REPORT.md. This folder augments, but does not overwrite, the original revenue layer or production database.

## Run From the Project Root

```sh
python3 scripts/build_specific_product_revenue_v2.py
python3 scripts/audit_specific_product_revenue_v2.py --run-tests --backend-python /path/to/backend/venv/bin/python
python3 scripts/report_specific_product_revenue_v2.py
```

The first command uses cached sources by default and does not need an OpenAI key.
For a bounded official refresh, use `--max-sec-submissions 16 --max-fetch 28`.
Set SEC_USER_AGENT to an appropriate research contact before SEC requests.
`--allow-synthetic-proxy-dns` is only for the local public-host proxy environment;
it does not disable TLS verification or permit private/loopback destinations.

Use `--output-dir technology/outputs/product_revenue_intelligence_v2_shadow/specific_product_revenue_v2_NEXT`
for a later release. If protected source data changed, inspect it and start a new release baseline;
do not delete the old baseline to conceal drift. No background scheduler is installed.

## Interpretation Contract

- `revenue_amount` is the official same-scope reported/rounded number; empty is not zero.
- `reported_lower_bound` is not an exact point estimate and remains in a separate column.
- `granularity` distinguishes product families, branded suites, bundles, platforms and models.
- `sales_scope`, `geography`, `customer_scope` prevent partial sales from becoming global totals.
- `company_scope_status` preserves manual universe decisions. VTIX remains reference/out-of-subsector.
- `additivity` forbids summing overlapping scopes, such as Microsoft Cloud and Azure.
- `forecast_eligible=no`: this supplement is not a ready-made predictive training panel.
- `source_filed_date` is the disclosure date, not the revenue period; versions retain accession/context.
- Conflicting source amounts are quarantined, not silently overwritten or averaged.
- Same-scope exact name/alias links never assign a parent's numeric total to a child product.

The numeric fields in `configs/named_revenue_reference_checks.json` are test expectations only;
the extraction path never reads that file. Actual numbers come from original filing/IR evidence.
New source names/grains are configured in `configs/specific_revenue_discovery_rules.json`.

## Unit/ASP Input

Use `product_revenue_pipeline/data/input/specific_product_unit_asp_evidence.csv`.
Rows must reference a cached, verified official source URL for the same issuer. Exact evidence
must support the named scope, start/end dates, geography and realized measure/value. Pair
`units_sold` with `realized_net_asp`; a list price, capacity statement or forecast is rejected.
The current implementation only emits low-confidence arithmetic estimates requiring review;
unsourced bounds are rejected and core numeric display remains disabled. There are no real pairs yet.

## Tests and Reproducibility

Use the same environment as the main project: requests, BeautifulSoup, pandas, PyMuPDF, nbformat,
nbclient and ipykernel. Backend checks additionally need that backend's own test dependencies.
Test data and synthetic metric examples are confined to tests, never mixed with production observations.
The notebook recomputes counts, keys, source hashes and protections. It makes no network or paid model calls.
"""
    (output / "README.md").write_text(readme)
    nb = nbf.v4.new_notebook()
    nb.metadata["kernelspec"] = {"display_name": "Python 3", "language": "python", "name": "python3"}
    nb.cells = [
        nbf.v4.new_markdown_cell("# Named Product Revenue V2 Audit\n\n## Summary\nA shadow, source-backed increase in named reporting-scope coverage, not complete SKU revenue. No parent-to-child allocation or new forecasts."),
        nbf.v4.new_code_cell("from pathlib import Path\nimport csv, json, hashlib\nfrom collections import Counter\nOUT = Path.cwd()\ndef read(name):\n    with (OUT/name).open() as f: return list(csv.DictReader(f))\ndef sha(path):\n    return hashlib.file_digest(Path(path).open('rb'), 'sha256').hexdigest()\nrows = read('product_revenue_observations_with_scope.csv')\nsummary = json.loads((OUT/'before_after_summary.json').read_text())\nprint({k: summary[k] for k in ['observations_before','observations_after','companies_before','companies_after','scopes_before','scopes_after']})"),
        nbf.v4.new_markdown_cell("## Grain and Method\nOne row per company, named scope, period and sales population. Compare fixed business keys; annual and quarterly records and overlapping bundles are not additive. Source replay measures provenance and rule consistency, not independent factual precision."),
        nbf.v4.new_code_cell("keys = ['scope_id','period_start','period_end','period_type','geography','customer_scope']\nassert len(rows) == len({tuple(r[k] for k in keys) for r in rows})\nassert len(rows) == summary['observations_after']\nassert len(read('company_revenue_coverage.csv')) == 768\nprint(Counter(r['period_type'] for r in rows))\nprint(Counter(r['granularity'] for r in rows))\nprint(Counter(status for ticker,status in {(r['ticker'],r['company_scope_status']) for r in rows}))"),
        nbf.v4.new_markdown_cell("## Source and Protection Checks\nRe-hash original evidence and protected input/release files. Report empty estimates rather than inventing units or prices."),
        nbf.v4.new_code_cell("for r in rows:\n    assert sha(r['source_path']) == r['source_sha256']\n    assert not (r['revenue_amount'] and r['reported_lower_bound'])\n    assert r['forecast_eligible'] == 'no'\n    assert r['additivity'] == 'not_additive_across_reporting_scopes'\nbase = json.loads((OUT/'protected_baseline.json').read_text())\nfor path, expected in base['files'].items(): assert sha(path) == expected\nfor path, expected in base['production'].items(): assert sha(path) == expected['sha256']\nprint({'replayed_source_hashes':len(rows), 'metric_estimates':len(read('realized_metric_revenue_estimates.csv'))})"),
        nbf.v4.new_markdown_cell("## Reference Cases and Regression Evidence\nFixed source-inspected regression cases are not a blind holdout accuracy study."),
        nbf.v4.new_code_cell("audit=json.loads((OUT/'independent_audit_summary.json').read_text())\nassert audit['status']=='pass' and all(audit['checks'].values())\ntests=json.loads((OUT/'regression_test_results.json').read_text())\nassert tests['status']=='pass'\nprint({'audit_checks':len(audit['checks']), 'tests':tests['test_count']})\nassert all(r['status']=='pass' for r in read('reference_case_checks.csv'))"),
        nbf.v4.new_markdown_cell("## Examples and Remaining Gaps\nQuarterly service revenue and an annual Azure lower bound are valid observations at different grains. Neither establishes individual SKU totals. Only 4/981 strict identities link; discovery and disclosure gaps remain."),
        nbf.v4.new_code_cell("[{k:r[k] for k in ['ticker','product_name','period_start','period_end','revenue_amount','reported_lower_bound','granularity','source_url']} for r in rows if (r['scope_id']=='BLZE:b2_cloud_storage' and r['period_end']=='2026-06-30') or r['scope_id']=='MSFT:azure']"),
    ]
    if execute:
        NotebookClient(nb, timeout=180, kernel_name="python3", resources={"metadata": {"path": str(output)}}).execute()
    nbf.validate(nb)
    nbf.write(nb, output / "revenue_v2_audit.ipynb")
    print(output / "REPORT.md")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_REVENUE / "specific_product_revenue_v2")
    parser.add_argument("--no-execute", action="store_true")
    args = parser.parse_args()
    build(args.output_dir, not args.no_execute)
