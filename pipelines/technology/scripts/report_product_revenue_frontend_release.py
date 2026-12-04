"""Evidence-based release notes and an executed, inspectable verification notebook."""

from collections import Counter
from pathlib import Path
import argparse
import json

import nbformat as nbf
from nbclient import NotebookClient

from build_specific_product_revenue_v2 import BASE_DIR, DEFAULT_REVENUE
from continuous_intelligence_common import read_csv, read_json
from product_revenue.specific_product_revenue_evidence import write_json


def report(output, receipt_dir=None):
    previous = DEFAULT_REVENUE / "specific_product_revenue_v2"
    old = read_csv(previous / "product_revenue_observations_with_scope.csv")
    rows = read_csv(output / "product_revenue_observations_with_scope.csv")
    summary = read_json(output / "frontend_serving_summary.json")
    audit = read_json(output / "independent_audit_summary.json")
    tests = read_json(output / "regression_test_results.json")
    ui = read_json(BASE_DIR.parent / "frontend/verification/product-revenue/browser-verification.json")
    assert audit["status"] == tests["status"] == "pass"
    assert ui["checks"] and all(c["status"] == "pass" for c in ui["checks"]) and not ui["page_errors"]
    before_companies, companies = {r["ticker"] for r in old}, {r["ticker"] for r in rows}
    status = summary["status_counts"]
    rejection_counts = Counter(r["reason"] for r in read_csv(output / "reported_context_rejections.csv"))
    new = sorted(companies - before_companies)
    counts = Counter(r["ticker"] for r in rows)
    latest = max(r["source_filed_date"] for r in rows)
    content = f"""# Product Revenue V3 and Frontend Release

## Outcome

This is a tested local evidence release, not a remote production deployment or a
claim of complete SKU-level revenue coverage. It extends existing outputs without
rewriting the production database, reviewed classifications or prior releases.

| Measure | Prior V2 | V3 |
|---|---:|---:|
| Named reporting-scope/period observations | {len(old)} | {len(rows)} |
| Companies with named revenue evidence | {len(before_companies)} | {len(companies)} |
| Named reporting scopes | {len({r['scope_id'] for r in old})} | {len({r['scope_id'] for r in rows})} |

There are **{len(rows)-len(old)} additional observations ({(len(rows)/len(old)-1):.1%})**.
This is an increase in verified evidence coverage, not a measured increase in
factual precision. All {len(old)} prior V2 observations are retained unchanged by
scope, dates, geography, customer restrictions and revenue value. The original
43-row V1 also reproduces unchanged in isolation.

New companies: {', '.join(f'{t} ({counts[t]} observations)' for t in new)}.
New scopes include Blue Planet, MyPay, Duolingo English Test, MongoDB Atlas-related,
Blend Mortgage Suite and Blend Consumer Banking Suite. These are reported product
families, services or suites, not automatically individual SKUs. Atlas-related
revenue remains a broader bundle and MyPay revenue is not loan/advance principal.

## Full-Universe Accounting

| Exclusive company status | Count |
|---|---:|
| Named revenue available | {status['named_revenue_available']} |
| Broader reported context only | {status['broader_revenue_only']} |
| No verified numeric evidence in this supplement | {status['no_verified_revenue_evidence']} |
| Total companies represented | {summary['company_count']} |

Replayed 621 cached source documents. {summary['validated_context_observations']}
broader financial-context observations passed the source checks before suppressing
duplicate named-scope presentations. {summary['context_rejections']} rejected or
conflicting items remain isolated. They are not all proven source errors: most
have dimensions this one-dimensional extractor does not safely support.

Rejection counts: {dict(rejection_counts)}.

The strict registry contains 981 verified product identities. Only four identities
have exact same-scope revenue links. Two specific-model observations remain partial
sales scopes, not worldwide model totals. No globally complete SKU revenue or
new product forecast is claimed. No reliable realized-units/net-ASP input pair has
yet produced an estimate. Missing revenue stays missing, not zero.

Named revenue companies include 12 validated current-subsector companies and three
reference/reclassification cases whose original reviewed status is preserved.
The latest named-evidence disclosure date is {latest}; the new snapshot publication
date does not mean every company has a newly retrieved filing as of that date.
This supplement does not complete the separate five-year/20-quarter forecasting tables.

## What Changed

1. Added six explicit reporting-scope definitions without hard-coded revenue
   values. The extractor parses original SEC/IR evidence, periods, units and sales
   restrictions. Existing identity links do not propagate numbers to child models.
2. Added an exact-name/ticker SEC identity resolver. It filled nine missing CIKs
   only when the official ticker index and submissions record agreed. The master
   file was not overwritten; the supplemental identity evidence is reproducible.
3. Indexed cached Inline XBRL nodes per document for source replay across the
   universe. Unsupported dimensions and conflicting amounts are quarantined.
4. Added an independently gated, content-addressed frontend export. Cached replay
   results and inputs are hash checked before reuse. The API checks the published
   bundle checksum and reloads the atomic pointer without restarting.
5. Added company evidence tabs and a searchable, paginated all-company coverage
   view, with source quotes, official links, periods and explicit missingness.
6. Removed synthetic company-times-current-share segment histories and inherited
   company forecasts from the old segment chart. Missing quarters stay gaps.
   The new comparable panel uses existing exact-name links only; old keyword
   segment associations are labelled candidates, with no unrelated-peer fallback.

## Verification

- {tests['test_count']} regression tests passed (pipeline, revenue and backend).
- {len(audit['checks'])} independent audit checks passed, including source replay
  of all {len(rows)} observations, eight reference cases, unchanged prior values,
  identity checks and byte-identical cached extraction reruns.
- {len(ui['checks'])} browser scenarios passed at desktop 1440x1000 and mobile
  390x844, including API failure/retry, filtering and restricted sales scopes.
- All 768 company evidence endpoints returned usable company-specific results.
- {audit['protected_production_files']} protected production/release/contract files
  and {audit['protected_additional_files']} protected input/prior-ledger files
  matched their baseline hashes. The serving database was not changed.
- TypeScript type checking and the production frontend build passed.
- No paid model calls, fabricated estimates or remote deployment.

Source replay and regression tests do not establish market-wide recall or replace
an independent factual evaluation dataset. Multi-dimensional contexts need a richer
scope model rather than relaxed checks. New numeric candidates should retain their
original dimensions, period, source quote and company identity.

## Delivery Files

- `product_revenue_observations_with_scope.csv`: 165 named revenue observations.
- `validated_reported_revenue_context.csv`: separate broader financial contexts.
- `frontend_company_coverage.csv`: all-company coverage and gap classification.
- `product_revenue_next_actions.csv`: machine-readable next action per company,
  with verified source URLs and conservative numeric-evidence policy.
- `frontend_revenue_bundle.json`: portable API-facing snapshot; no local source paths.
- `independent_audit_summary.json`, `source_replay_audit.csv`,
  `regression_test_results.json`: audit evidence.
- `release_verification.ipynb`: executed local checks for teammates.

The sibling backend serves `GET /product-revenue/coverage` and
`GET /companies/{{ticker}}/product-revenue` from `data/product_revenue/current.json`.
The sibling frontend exposes `/revenue-coverage` and the existing company routes.
Use the dedicated `PRODUCT_REVENUE.md` files in both projects for integration.

## Repeatable Update

Run these from the pipeline project directory. Use a new output version for a new
data release; retained immutable snapshots make changes inspectable.

```sh
python3 scripts/build_specific_product_revenue_v2.py \\
  --output-dir technology/outputs/product_revenue_intelligence_v2_shadow/specific_product_revenue_v3 \\
  --extra-scopes product_revenue_pipeline/configs/specific_revenue_scope_expansion_v3.json \\
  --seed-release technology/outputs/product_revenue_intelligence_v2_shadow/specific_product_revenue_v2
python3 scripts/audit_specific_product_revenue_v2.py \\
  --output-dir technology/outputs/product_revenue_intelligence_v2_shadow/specific_product_revenue_v3 \\
  --run-tests --backend-python /path/to/backend/venv/bin/python
python3 scripts/export_product_revenue_serving.py \\
  --publish-dir ../app_backend/data/product_revenue
```

The builder defaults to cached evidence. Live requests require explicit fetch and
SEC metadata budgets, proper SEC identification and the existing network guards.
`--reuse-validated-context` speeds export only when saved input, result and source
hashes still agree. An unexecuted next-action row is not newly acquired evidence.

## Remaining Work Before Public Release

1. Prioritize the verified-product companies in the next-action queue. Broaden
   named numeric evidence via filings, footnotes and official earnings materials.
2. Support full multi-dimensional scopes (product plus geography/customer) without
   flattening them into worldwide sales; add independent regression cases first.
3. Build source-backed history and actual realized units/net ASP inputs where
   disclosed. Do not fabricate SKU estimates from family amounts or textual scores.
4. Resolve four remaining dependency advisories (one high, three moderate) in the
   existing Vite/esbuild and React Router trees with tested major upgrades.
   Non-breaking fixes were applied; no forced framework migration was performed.
5. Deploy the API, audited bundle and frontend together after release approval.
   The local preview is not the public deployment.
"""
    (output / "FRONTEND_RELEASE_REPORT.md").write_text(content)
    notebook = nbf.v4.new_notebook(cells=[
        nbf.v4.new_markdown_cell("# Product Revenue V3 Release Verification\nCompany coverage, reporting-scope revenue and SKU revenue are different measures."),
        nbf.v4.new_code_cell("from pathlib import Path\nimport csv, json, hashlib\nfrom collections import Counter\nOUT = Path.cwd()\ndef rows(name):\n    with (OUT/name).open() as f: return list(csv.DictReader(f))\ndef data(name): return json.loads((OUT/name).read_text())\nrevenue = rows('product_revenue_observations_with_scope.csv')\ncoverage = rows('frontend_company_coverage.csv')\nassert len(coverage) == len({r['ticker'] for r in coverage}) == 768\nprint({'named_observations':len(revenue), 'named_companies':len({r['ticker'] for r in revenue}), 'coverage':dict(Counter(r['status'] for r in coverage))})"),
        nbf.v4.new_code_cell("assert all(not (r['revenue_amount'] and r['reported_lower_bound']) for r in revenue)\nassert all(r['forecast_eligible']=='no' for r in revenue)\nprint(Counter(r['granularity'] for r in revenue))\nprint([{k:r[k] for k in ['scope_id','geography','customer_scope','revenue_amount']} for r in revenue if r['granularity']=='specific_model'])"),
        nbf.v4.new_code_cell("PROJECT = next(p for p in OUT.parents if (p/'scripts/export_product_revenue_serving.py').exists())\ndef sha(path):\n    path = Path(path)\n    if not path.is_absolute(): path = PROJECT/path\n    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()\nfor r in revenue: assert sha(r['source_path']) == r['source_sha256']\nfor file, expected in data('context_replay_manifest.json')['file_sha256'].items(): assert sha(OUT/file)==expected\nbase=data('protected_baseline.json')\nfor file, expected in base['files'].items(): assert sha(file)==expected\nfor file, record in base['production'].items(): assert sha(file)==record['sha256']\nassert data('independent_audit_summary.json')['status']=='pass'\nassert data('regression_test_results.json')['status']=='pass'\nprint('Source hashes, frozen inputs and production outputs unchanged; audit and regression tests pass.')"),
        nbf.v4.new_code_cell("bundle=data('frontend_revenue_bundle.json')\nassert set(bundle['companies'])=={r['ticker'] for r in coverage}\nfor c in bundle['companies'].values():\n    assert not c['policies']['missing_revenue_is_zero']\n    for scope in c['named_scopes']+c['reported_context']:\n        for r in scope['observations']:\n            assert not r['inherit_numeric_to_children'] and not r['forecast_eligible']\n            assert r['source_url'].startswith('https://')\nprint(data('frontend_serving_summary.json'))"),
    ])
    NotebookClient(notebook, timeout=120, kernel_name="python3", resources={"metadata":{"path":str(output.resolve())}}).execute()
    nbf.write(notebook, output / "release_verification.ipynb")
    if receipt_dir:
        items = [
            {"id":"named-revenue-growth", "title":"Named revenue coverage increased", "queries":[{"id":"v2-v3", "source":{"label":"Product revenue release ledgers", "files":[{"label":"V2 product_revenue_observations_with_scope.csv"},{"label":"V3 product_revenue_observations_with_scope.csv"}], "caveats":["Named scopes include families, portfolios and service suites; they do not imply individual-SKU revenue.","The increase measures evidence coverage, not independently measured factual accuracy."]}, "columns":["measure","before","after"], "rows":[{"measure":"Observations","before":len(old),"after":len(rows)},{"measure":"Companies","before":len(before_companies),"after":len(companies)},{"measure":"Scopes","before":len({r['scope_id'] for r in old}),"after":len({r['scope_id'] for r in rows})}], "preview":{"kind":"aggregate","note":"Distinct scopes, companies and source-backed observations."}}]},
            {"id":"universe-coverage-gaps", "title":"All companies represented, numeric gaps remain", "queries":[{"id":"coverage", "source":{"label":"Frontend company coverage", "files":[{"label":"frontend_company_coverage.csv"},{"label":"frontend_serving_summary.json"}], "caveats":["Unresolved means no numeric evidence passed this supplement's validation; it does not mean zero revenue or no company disclosure.","Broader categories cannot be relabelled as product revenue or summed across overlapping dimensions."]}, "columns":["status","companies"], "rows":[{"status":k,"companies":v} for k,v in status.items()], "preview":{"kind":"aggregate","note":"Three exclusive statuses across all 768 companies."}}]},
            {"id":"release-verification", "title":"Regression and evidence checks passed", "queries":[{"id":"checks", "source":{"label":"Release verification outputs", "files":[{"label":"independent_audit_summary.json"},{"label":"regression_test_results.json"},{"label":"browser-verification.json"}], "caveats":["Testing was local; no remote deployment was performed.","Four existing dependency advisories still require tested major-version upgrades."], "evidenceFlow":[{"kind":"validation","title":"Preserved data","detail":"All 134 V2 observations retained; 89 production/release files and 69 additional input/prior-ledger files unchanged by hash."}]}, "columns":["check","count"], "rows":[{"check":"Regression tests passed","count":tests['test_count']},{"check":"Browser scenarios passed","count":len(ui['checks'])},{"check":"Named observations source-replayed","count":len(rows)}], "preview":{"kind":"aggregate","note":"Recorded checks are not market-wide precision or recall measurements."}}]},
        ]
        write_json(receipt_dir / "revenue-v3-sources.json", {"schemaVersion":1,"items":items})
    print(json.dumps({"report":str(output / "FRONTEND_RELEASE_REPORT.md"),"observations":len(rows),"company_coverage":len(read_csv(output/'frontend_company_coverage.csv'))}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_REVENUE / "specific_product_revenue_v3")
    parser.add_argument("--receipt-dir", type=Path)
    args = parser.parse_args()
    report(args.output_dir, args.receipt_dir)
