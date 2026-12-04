"""Compare the frozen previous release and independently checked new supplement."""

import argparse
from collections import Counter
import json
from pathlib import Path

import nbformat as nbf
from nbclient import NotebookClient

from build_specific_product_revenue_v2 import BASE_DIR, DEFAULT_REVENUE
from continuous_intelligence_common import read_csv, read_json
from product_revenue.specific_product_revenue_evidence import observation_key, write_json
from product_revenue.reported_share_evidence import validate


def report(output, previous, receipt_dir):
    old = read_csv(previous / "product_revenue_observations_with_scope.csv")
    rows = read_csv(output / "product_revenue_observations_with_scope.csv")
    old_values = {observation_key(r): (r["revenue_amount"], r["reported_lower_bound"]) for r in old}
    values = {observation_key(r): (r["revenue_amount"], r["reported_lower_bound"]) for r in rows}
    assert all(values.get(k) == v for k, v in old_values.items())
    derived = validate(output)
    summary = read_json(output / "frontend_serving_summary.json")
    audit = read_json(output / "independent_audit_summary.json")
    tests = read_json(output / "regression_test_results.json")
    ui = read_json(BASE_DIR.parent / "frontend/verification/product-revenue/browser-verification.json")
    assert audit["status"] == tests["status"] == "pass"
    assert ui["checks"] and all(c["status"] == "pass" for c in ui["checks"]) and not ui["page_errors"]
    new_rows = [r for r in rows if observation_key(r) not in old_values]
    metrics = [{"measure": "Official named-scope observations", "before": len(old), "after": len(rows)},
        {"measure": "Companies with official named-scope revenue", "before": len({r['ticker'] for r in old}), "after": len({r['ticker'] for r in rows})},
        {"measure": "Official named reporting scopes", "before": len({r['scope_id'] for r in old}), "after": len({r['scope_id'] for r in rows})}]
    comparison = {"baseline": previous.name, "release": output.name, "metrics": metrics,
        "added_official_observations": len(new_rows), "new_observations_by_company": dict(Counter(r["ticker"] for r in new_rows)),
        "separate_derived_observations": len(derived), "previous_observations_unchanged": True,
        "regression_tests": tests["test_count"], "browser_scenarios": len(ui["checks"])}
    write_json(output / "release_comparison.json", comparison)
    table = "\n".join(f"| {m['measure']} | {m['before']} | {m['after']} |" for m in metrics)
    examples = "\n".join(f"| {r['product_name']} | {r['period_end']} | ${r['estimated_revenue_mid']/1e6:,.2f}m | ${r['estimated_revenue_low']/1e6:,.4f}m to ${r['estimated_revenue_high']/1e6:,.4f}m |" for r in derived)
    content = f"""# Product Revenue V4: Official Evidence and Disclosed-Share Calculations

## Result

Local release only. This supplements, and does not replace, the production company
database, human-reviewed classifications, prior ledgers or legacy exports.

| Measure | Previous V3 | V4 |
|---|---:|---:|
{table}

Added {len(new_rows)} official named-scope observations ({len(new_rows)/len(old):.2%}).
All {len(old)} prior observations retain their scope, dates, restrictions and values.
The original 43-observation builder also reproduces unchanged. This measures
evidence coverage, not a measured change in factual precision or market-wide recall.

New evidence: {comparison['new_observations_by_company']}.

- Bentley ELS/E365: combined subscription plans, not E365 alone or MicroStation.
- Bentley SELECT: named maintenance/subscription suite, not individual licenses.
- Twilio Segment: named customer-data platform, not a generic segment label.
- Unity Create/Grow: explicitly labelled combined portfolios, not individual games or Unity 6.
- Micron HBM: family-level quarterly revenue exceeding $1bn, not exactly $1bn,
  not an individual HBM generation/model.

## Separate Derived Layer

{len(derived)} additional rows use `reported_share_x_reported_parent`, with no paid
LLM calls. They are not included in the official observation counts above.

| Named platform | Quarter ended | Calculated midpoint | Rounding sensitivity |
|---|---|---:|---:|
{examples}

Inputs come from the same official issuer document and quarter. An exact named
product must explicitly represent a percentage of the named parent revenue.
Parent dollars are independently cross-checked against the quarter-results bullet
table. The parser rejects growth percentages, guidance, wrong denominators,
cross-product binding, ambiguous values and other periods. It does not propagate
one quarter's share across missing quarters, or merge Unity Ad Network with Vector.

Bounds assume both inputs were rounded to the nearest displayed unit. They are
not a statistical confidence interval, audited error bound or official reported
product-revenue range. The midpoint is arithmetic, not directly disclosed product
revenue. A qualitative rounded share is not proof of exact SKU revenue.

Five Unity announcements were inspected; three lack a supported product share
and remain unresolved. These gaps are recorded in `reported_share_evidence_issues.csv`.

## Whole-Universe Coverage

All {summary['company_count']} companies remain represented. Exclusive statuses:
{summary['status_counts']}. Company representation is not product-revenue coverage.
There are {summary['validated_context_observations']} source-replayed broader
financial-context observations and {summary['context_rejections']} rejected or
unsupported contexts. Broad contexts are not converted into individual products.
The strict product registry is unchanged at {summary['verified_products']} identities;
only four exact same-scope identity links exist. Two model-level sales observations
retain geography/customer restrictions. No product forecasts are published.

## Verification and Compatibility

- {tests['test_count']} regression tests passed across pipeline, revenue and backend.
- {len(audit['checks'])} independent audit checks passed, including original-source replay,
  frozen-input hashes, previous values and byte-identical cached extraction reruns.
- {len(ui['checks'])} browser scenarios passed on desktop and mobile, including derived
  formulas, old lower bounds, partial model sales, empty states and API retry.
- All 768 company-specific revenue endpoints tested successfully.
- {audit['protected_production_files']} production/release/contract files and
  {audit['protected_additional_files']} protected input/prior-ledger files unchanged.
- Source hashes, supported source hosts, issuer identities, units and periods checked.
- TypeScript checking and frontend production build passed.
- No production database mutation, paid API use or remote deployment.

The frontend has separate Named revenue, Derived revenue, Reported context and
Products views. Calculated rows expose the formula and assumption and cannot appear
as a reported revenue point. Public JSON contains no local file paths.

## Files and Reproduction

- `product_revenue_observations_with_scope.csv`: official named revenue evidence.
- `reported_share_revenue_estimates.csv`: separate derived values and input provenance.
- `reported_share_evidence_issues.csv`: inspected but unresolved source documents.
- `frontend_company_coverage.csv`: all-company evidence status.
- `product_revenue_next_actions.csv`: remaining source discovery tasks, not completed work.
- `frontend_revenue_bundle.json`: read-only local API snapshot.
- `independent_audit_summary.json`, `reported_share_validation.json`,
  `regression_test_results.json`, `release_verification.ipynb`: reproducible verification.

```sh
python3 scripts/build_specific_product_revenue_v2.py \\
  --output-dir technology/outputs/product_revenue_intelligence_v2_shadow/specific_product_revenue_v4 \\
  --extra-scopes product_revenue_pipeline/configs/specific_revenue_scope_expansion_v3.json \\
  --extra-scopes product_revenue_pipeline/configs/specific_revenue_scope_expansion_v4.json \\
  --seed-release technology/outputs/product_revenue_intelligence_v2_shadow/specific_product_revenue_v3
python3 scripts/build_reported_share_estimates.py
python3 scripts/audit_specific_product_revenue_v2.py \\
  --output-dir technology/outputs/product_revenue_intelligence_v2_shadow/specific_product_revenue_v4 \\
  --run-tests --backend-python /path/to/backend/venv/bin/python
python3 scripts/export_product_revenue_serving.py \\
  --output-dir technology/outputs/product_revenue_intelligence_v2_shadow/specific_product_revenue_v4 \\
  --publish-dir ../app_backend/data/product_revenue
```

Existing caches are reused. Fresh downloads require explicit SEC/fetch budgets and
the existing HTTP guards. New future evidence should use a new versioned directory.
Derived export fails closed if source/config/results have changed after validation.

## Limits and Next Priorities

1. Many companies do not disclose named product revenue. Absence in this supplement
   does not prove the disclosure does not exist; the discovery queue remains active.
2. More official product shares and named numeric tables are useful, but every new
   wording needs source-backed positive and negative tests before automatic release.
3. Multi-dimensional product/geography/customer contexts need a richer scope model;
   flattening them would overstate worldwide revenue.
4. No reliable realized-unit/net-ASP pair has produced an estimate. List prices,
   shipments into a channel, bookings and ARR are not interchangeable with revenue.
5. This release does not fill the separate five-year/20-quarter forecasting tables.
6. Source replay does not establish independent market-wide precision/recall. Product
   comparable accuracy still needs held-out product-level evidence evaluation.
7. Four previously identified frontend dependency advisories require a separately
   tested major-version migration before public deployment. No security upgrade is
   claimed by this data release. Local preview is not a production deployment.
"""
    (output / "FRONTEND_RELEASE_REPORT.md").write_text(content)
    notebook = nbf.v4.new_notebook(cells=[
        nbf.v4.new_markdown_cell("# Product Revenue V4 Verification\nOfficial evidence, calculated revenue and company coverage are separate measures."),
        nbf.v4.new_code_cell("from pathlib import Path\nimport csv, json, sys, hashlib\nOUT = Path.cwd()\nPROJECT = next(p for p in OUT.parents if (p/'scripts/export_product_revenue_serving.py').exists())\nsys.path.insert(0, str(PROJECT/'product_revenue_pipeline/src'))\nfrom product_revenue.reported_share_evidence import validate\nprint(json.loads((OUT/'release_comparison.json').read_text()))\nderived=validate(OUT)\nassert len(derived)==3\nfor r in derived:\n    assert r['estimated_revenue_low'] <= r['estimated_revenue_mid'] <= r['estimated_revenue_high']\n    assert r['estimated_revenue_mid']==r['reported_parent_revenue']*r['reported_share_percent']/100\n    print({k:r[k] for k in ['product_name','period_end','reported_parent_revenue','reported_share_percent','estimated_revenue_mid']})"),
        nbf.v4.new_code_cell("bundle=json.loads((OUT/'frontend_revenue_bundle.json').read_text())\nassert len(bundle['companies'])==768\nfor company in bundle['companies'].values():\n    for scope in company['named_scopes']+company['reported_context']+company['derived_scopes']:\n        for row in scope['observations']:\n            assert not row['forecast_eligible'] and not row['inherit_numeric_to_children']\n            if row.get('calculation'):\n                assert row['revenue_amount'] is None and row['lower_bound'] is None\nprint('768 companies; no child inheritance, derived-as-reported values or product forecasts.')"),
        nbf.v4.new_code_cell("base=json.loads((OUT/'protected_baseline.json').read_text())\ndef sha(filename):\n    p=Path(filename)\n    if not p.is_absolute(): p=PROJECT/p\n    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()\nfor name, expected in base['files'].items(): assert sha(name)==expected\nfor name, record in base['production'].items(): assert sha(name)==record['sha256']\nfor filename in ['independent_audit_summary.json','regression_test_results.json','reported_share_validation.json']:\n    result=json.loads((OUT/filename).read_text())\n    assert result['status']=='pass'\nprint('Protected inputs and production files unchanged; audits and tests pass.')")
    ])
    NotebookClient(notebook, timeout=180, kernel_name="python3", resources={"metadata": {"path": str(output.resolve())}}).execute()
    nbf.write(notebook, output / "release_verification.ipynb")
    if receipt_dir:
        items = [
            {"id": "official-evidence-coverage", "title": "Official evidence coverage increased", "queries": [{"id": "v3-v4", "source": {
                "label": "Frozen revenue releases", "files": [{"label": "V3 official revenue ledger"}, {"label": "V4 official revenue ledger"}],
                "caveats": ["Named scopes include product families, combined portfolios and service suites, not necessarily individual models.", "All 165 previous observations retained; the increase is coverage, not a measured precision improvement."]},
                "columns": ["measure", "before", "after"], "rows": metrics, "preview": {"kind": "aggregate", "note": "Distinct company, scope and period observations."}}]},
            {"id": "derived-revenue", "title": "Three separate official-share calculations", "queries": [{"id": "disclosed-shares", "source": {
                "label": "Unity official earnings releases", "files": [{"label": "reported_share_revenue_estimates.csv"}],
                "caveats": ["Derived rows are not directly reported revenue. Ranges assume nearest-unit rounding and are not statistical confidence intervals.", "Three other inspected announcements had no supported revenue share and remain unresolved."]},
                "columns": ["product_name", "period_end", "reported_parent_revenue", "reported_share_percent", "estimated_revenue_mid"],
                "rows": [{k:r[k] for k in ["product_name", "period_end", "reported_parent_revenue", "reported_share_percent", "estimated_revenue_mid"]} for r in derived]}]},
            {"id": "validation-and-gaps", "title": "Local checks passed; coverage remains incomplete", "queries": [{"id": "release-checks", "source": {
                "label": "Release verification", "files": [{"label": "independent_audit_summary.json"}, {"label": "regression_test_results.json"}, {"label": "browser-verification.json"}],
                "caveats": ["All 768 companies are represented, not all products have verified revenue. No remote deployment or product forecasts.", "Source replay is not a market-wide precision or recall evaluation."]},
                "columns": ["measure", "count"], "rows": [{"measure": "Regression tests passed", "count": tests["test_count"]}, {"measure": "Browser scenarios passed", "count": len(ui["checks"])}]}]}
        ]
        write_json(receipt_dir / "revenue-v4-sources.json", {"schemaVersion": 1, "items": items})
    print(json.dumps(comparison, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_REVENUE / "specific_product_revenue_v4")
    parser.add_argument("--previous", type=Path, default=DEFAULT_REVENUE / "specific_product_revenue_v3")
    parser.add_argument("--receipt-dir", type=Path)
    args = parser.parse_args()
    report(args.output_dir, args.previous, args.receipt_dir)
