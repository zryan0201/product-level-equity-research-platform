"""Build a source-backed revenue improvement report and executable QA notebook."""

import argparse
from collections import Counter
import sys

import nbformat as nbf

from audit_specific_product_revenue_evidence import OUTPUT
from build_product_description_report import run_regressions
from continuous_intelligence_common import read_csv, read_json
from product_revenue.specific_product_revenue_evidence import STRICT_PATH


def build_report(backend_python=sys.executable, run_tests=False):
    if run_tests:
        run_regressions(OUTPUT, backend_python)
    summary = read_json(OUTPUT / "run_summary.json")
    audit = read_json(OUTPUT / "independent_audit_summary.json")
    tests = read_json(OUTPUT / "regression_test_results.json")
    if summary.get("status") != "pass" or audit.get("status") != "pass":
        raise RuntimeError("Validate the numeric ledger before reporting")
    rows = read_csv(OUTPUT / "specific_product_revenue_observations.csv")
    strict_count = len(read_csv(STRICT_PATH))
    historical_count = sum(r["partition_status"].startswith("individual_comparative_fact") for r in rows)
    preexisting_fact_count = summary["cached_xbrl_observations"] - historical_count
    companies = Counter(r["ticker"] for r in rows)
    headline = (f"{len(rows)} source-backed observations across {summary['scopes_with_numeric_observations']} "
                f"named scopes and {len(companies)} companies; two model-level observations have restricted sales scope.")
    company_table = "\n".join(f"| {ticker} | {count} |" for ticker, count in sorted(companies.items()))
    report = f"""# Specific Product Revenue: Verified Improvement

{headline}

## Before and After

- The existing strict registry still has {strict_count} products. The old core revenue table
  remains unchanged and still contains no approved numeric SKU estimates.
- A separate named-scope ledger now exposes {len(rows)} official observations:
  {summary['new_live_narrative_observations']} from newly downloaded official narrative sources and
  {summary['cached_xbrl_observations']} from reprocessing existing filing XBRL, including comparative years.
- Of the latter, {preexisting_fact_count} current-year named facts already existed in the broad dimension
  table; {historical_count} comparative-year facts were recovered from those same cached filings.
  These are not all newly discovered facts and not {len(rows)} new exact SKU values.
- {summary['point_or_rounded_observations']} observations have reported point/rounded amounts;
  one is a strict lower bound with a deliberately blank point-value field.
- The new ledger links to {summary['distinct_existing_product_ids_linked']} existing strict product IDs;
  {summary['research_queue_rows']} strict IDs still lack an exact-scope observation in this layer.
  MI308 and H20 are new source-confirmed reporting scopes, not silent insertions into the old registry.

| Company | Observations, including separate years |
| --- | ---: |
{company_table}

This is a focused first tranche, not full-market product-revenue coverage.

## Concrete Evidence

- **AMD Instinct MI308, Q4 FY2025:** approximately **USD 390 million to China**.
  This is actual model-specific regional revenue, not global MI308 revenue.
  [AMD official release](https://ir.amd.com/news-events/press-releases/detail/1276/amd-reports-fourth-quarter-and-full-year-2025-financial-results)
- **NVIDIA H20, Q2 FY2026:** approximately **USD 650 million of unrestricted sales
  to one customer outside China**. A USD 180 million inventory-reserve release in
  the same paragraph is not product revenue and is excluded.
  [NVIDIA official release](https://investor.nvidia.com/news/press-release-details/2025/NVIDIA-Announces-Financial-Results-for-Second-Quarter-Fiscal-2026/default.aspx)
- **NVIDIA Blackwell, Q4 FY2025:** **USD 11.0 billion for the architecture/platform
  family**, not for B200, GB200 or any individual child model.
  [NVIDIA CFO commentary](https://investor.nvidia.com/files/doc_financials/2025/Q425/Q4FY25-CFO-Commentary.pdf)
- **AMD Instinct, FY2024:** **more than USD 5 billion**. The ledger stores a strict
  lower bound and no exact point estimate; it does not assign the amount to MI300.
  [AMD official release](https://ir.amd.com/news-events/press-releases/detail/1236/amd-reports-fourth-quarter-and-full-year-2024-financial-results)

Other rows include iPhone, iPad, Mac, QuickBooks accounting families, Microsoft 365
and Dynamics suites, and Salesforce's disclosed product groupings. Salesforce's
Platform/Slack/Other amount is a bundle, not Slack-alone revenue. Each XBRL row
links to its official filing archive, cached filing, context, unit and original row.

## Why This Is Better

The improvement is **disclosure recall and scope correctness**, not an asserted
percentage improvement in true SKU estimation accuracy. XBRL tables and official
revenue sentences complement each other. Aliases carry no numbers; sources carry
all amounts. Deterministic code binds product -> period -> geographic/customer
scope -> value -> evidence. Broader scopes remain visibly broader.

We also recovered three annual reporting periods for {preexisting_fact_count} named groups from the
same filings. Historical facts retain their actual context dates and current
filing provenance. They may be recast comparatives, not point-in-time observations.

## Verification and Non-Regression

- Required checks: {summary['required_checks']} passed, {summary['required_failures']} failed.
- Independent source replay: {audit['observations_replayed']} observations, {len(audit['replay_errors'])} failures.
- Cached-run repeatability: {audit['repeatability'].get('stable_export_count', 0)} data exports byte-identical.
- Protected production/release files: {audit['protected_production_files']}; original shadow files:
  {audit['protected_shadow_files']}; changed: {len(audit['changed_protected_files'])}.
- Regression suites: {tests.get('test_count', 'not run')} tests, status {tests.get('status', 'not run')}.
- No paid model calls. No inferred product allocations. No forecasts added.
- Two SEC URLs were unavailable; accessible official company sources supply the
  relevant claims. Blocked sources stay visible in the source manifest.

One existing historical panel labels NVIDIA's quarter ending 2025-01-26 with the
later filing's fiscal-year focus. This layer does **not** reuse that label: it
joins by actual period dates and takes FY2025 from the official earnings material.
The old panel was not silently rewritten. Broader panel fiscal-label remediation
remains separate follow-up work.

## Remaining Work

1. Extend validated official source discovery and name/grain configuration beyond
   this six-company tranche; the extraction machinery is reusable, the discovery
   configuration is not yet self-expanding.
2. Acquire same-model, same-period, same-geography realized sales volumes and net
   ASP evidence before releasing constrained estimates. No such validated pair
   was found here; list prices and production capacity are not substitutes.
3. Build as-of historical series and evaluate product forecasts before publishing
   them. Source-backed revenue does not by itself validate a predictive model.
4. Review frontend display integration separately. This ledger is queryable CSV/JSON
   and a standard cached postprocess, but it is not yet promoted to the production DB.

See `README.md` for commands and field semantics; `revenue_evidence_audit.ipynb`
recomputes counts and source/protected-file checks locally without paid APIs.
"""
    (OUTPUT / "REPORT.md").write_text(report, encoding="utf-8")
    nb = nbf.v4.new_notebook()
    nb.metadata["kernelspec"] = {"display_name": "Python 3", "language": "python", "name": "python3"}
    nb.cells = [
        nbf.v4.new_markdown_cell("# Specific Product Revenue Evidence Audit\n\n## tl;dr\n" + headline + "\n\nThe former strict SKU core remains unchanged. A new reporting-scope ledger exposes evidence without allocating family revenue to models."),
        nbf.v4.new_markdown_cell("## Context & Methods\nControlled name/grain aliases + cached Inline XBRL context replay + official HTML/PDF revenue-claim extraction. Dollar amounts are parsed from sources, not configured.\n\n### Key Assumptions\nFamily, bundle, geographic and customer scopes must stay distinct. Comparative facts are as presented in a later filing and may be restated. High confidence describes source matching, not calibrated SKU accuracy. No unit/ASP estimates or forecasts were created."),
        nbf.v4.new_code_cell("from pathlib import Path\nimport json, sys\nimport pandas as pd\nROOT = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / 'scripts/build_specific_product_revenue_evidence.py').exists())\nsys.path.insert(0, str(ROOT / 'scripts'))\nOUT = ROOT / 'technology/outputs/product_revenue_intelligence_v2_shadow/specific_product_revenue_evidence'"),
        nbf.v4.new_markdown_cell("## Data\nOne observation per scope, period, geography and customer cohort; multiple source copies are evidence, not additional revenues."),
        nbf.v4.new_code_cell("rows = pd.read_csv(OUT / 'specific_product_revenue_observations.csv', dtype=str, keep_default_na=False)\nsummary = json.loads((OUT / 'run_summary.json').read_text())\nassert rows.observation_id.is_unique\nassert not rows.duplicated(['scope_id','period_start','period_end','period_type','geography','customer_scope']).any()\nprint({'observations': len(rows), 'named_scopes': rows.scope_id.nunique(), 'companies': rows.ticker.nunique()})"),
        nbf.v4.new_markdown_cell("## Results\n### Coverage With Explicit Grain"),
        nbf.v4.new_code_cell("rows.groupby('granularity').agg(observations=('observation_id','count'), named_scopes=('scope_id','nunique'))"),
        nbf.v4.new_code_cell("point = pd.to_numeric(rows.revenue_amount, errors='coerce')\nlower = pd.to_numeric(rows.reported_lower_bound, errors='coerce')\ntotal = pd.to_numeric(rows.company_period_total, errors='raise')\nassert ((point.fillna(lower) >= 0) & (point.fillna(lower) <= total * 1.02)).all()\nassert rows.loc[rows.value_qualifier.eq('strict_lower_bound'), 'revenue_amount'].eq('').all()\nassert rows.loc[rows.sales_scope.eq('regional_or_customer_subset'), 'is_global_product_total'].eq('no').all()\npd.DataFrame({'origin': ['New official narrative evidence', 'Reprocessed cached filing XBRL'], 'observations': [rows.method.str.endswith('_narrative').sum(), rows.method.str.endswith('_xbrl').sum()]})"),
        nbf.v4.new_markdown_cell("### Four Evidence Examples\nUSD amounts are disclosed at different grains. Do not sum them across periods or overlapping scopes."),
        nbf.v4.new_code_cell("examples = rows[rows.ticker.isin(['AMD','NVDA'])]\nexamples[['ticker','product_name','granularity','fiscal_year','fiscal_period','period_end','revenue_amount','reported_lower_bound','geography','customer_scope','source_url']]"),
        nbf.v4.new_markdown_cell("### Replay and Non-Regression\nRecheck every original source and protected file. The recorded rebuild audit checks byte-identical exports."),
        nbf.v4.new_code_cell("from audit_specific_product_revenue_evidence import audit\nrecorded = json.loads((OUT / 'independent_audit_summary.json').read_text())\nassert recorded['repeatability']['status'] == 'pass'\nresult = audit()\nassert result['status'] == 'pass', result\nprint({k:v for k,v in result.items() if k not in ['repeatability','scope_caveat']})\ntests = json.loads((OUT / 'regression_test_results.json').read_text())\nassert tests['status'] == 'pass'\nprint({'regression_tests': tests['test_count']})"),
        nbf.v4.new_markdown_cell(f"## Takeaways\nThe measured gain is {len(rows)} traceable reporting-scope observations, including {summary['new_live_narrative_observations']} newly fetched disclosures and {summary['cached_xbrl_observations']} cached-XBRL observations. These are not exact global SKU revenues. Two specific models have scoped sales evidence, and one product family has only a lower bound. Extend sources and validate real unit/net-ASP evidence before releasing estimates; preserve unknowns and avoid child inheritance."),
    ]
    nbf.validate(nb)
    nbf.write(nb, OUTPUT / "revenue_evidence_audit.ipynb")
    print(str(OUTPUT / "REPORT.md"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-tests", action="store_true")
    parser.add_argument("--backend-python", default=sys.executable)
    args = parser.parse_args()
    build_report(args.backend_python, args.run_tests)
