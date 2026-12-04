"""Build a reproducible comparison notebook and a concise description-layer report."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import nbformat as nbf

from continuous_intelligence_common import BASE_DIR, CONTINUOUS_OUTPUT_DIR, read_csv, read_json, utc_now, write_json
from enrich_official_product_descriptions import existing_useful


def run_regressions(output: Path, backend_python: str):
    specs = [
        ("pipeline", BASE_DIR, [sys.executable, "-m", "unittest", "discover", "-s", "tests"], {}),
        ("revenue", BASE_DIR / "product_revenue_pipeline", [sys.executable, "-m", "unittest", "discover", "-s", "tests"], {"PYTHONPATH": "src"}),
        ("backend", BASE_DIR.parent / "app_backend", [backend_python, "-m", "pytest", "tests", "-q"], {}),
    ]
    rows = []
    for name, cwd, command, env in specs:
        result = subprocess.run(command, cwd=cwd, env={**os.environ, **env}, text=True,
                                capture_output=True, timeout=180)
        text = result.stdout + result.stderr
        match = re.search(r"Ran (\d+) tests|\b(\d+) passed", text)
        count = int(next(g for g in match.groups() if g)) if match else 0
        rows.append({"suite": name, "exit_code": result.returncode, "test_count": count,
                     "command": command, "cwd": str(cwd), "output": text[-8000:]})
        print(f"{name}: exit={result.returncode}, tests={count}", flush=True)
    write_json(output / "regression_test_results.json", {"completed_at": utc_now(), "suites": rows,
               "test_count": sum(r["test_count"] for r in rows), "status": "pass" if all(r["exit_code"] == 0 for r in rows) else "fail"})
    if any(r["exit_code"] for r in rows):
        raise RuntimeError("A regression suite failed")


def build_report(*, backend_python: str = sys.executable, test: bool = False):
    output = CONTINUOUS_OUTPUT_DIR / "description_enrichment"
    if test:
        run_regressions(output, backend_python)
    summary = read_json(output / "run_summary.json")
    audit = read_json(output / "independent_audit_summary.json")
    tests = read_json(output / "regression_test_results.json")
    if summary.get("status") != "pass" or audit.get("status") != "pass":
        raise RuntimeError("Run and independently validate enrichment before reporting")
    strict = read_csv(CONTINUOUS_OUTPUT_DIR / "verified_specific_product_registry_llm_guarded.csv")
    evidence = read_csv(output / "product_description_evidence.csv")
    sources = read_csv(output / "source_manifest.csv")
    live = [r for r in sources if r["cache_origin"] == "bounded_official_fetch" and r["status"] == "ok"]
    companies_before = Counter(r["ticker"] for r in strict if existing_useful(r))
    changed_companies = len({r["ticker"] for r in evidence})
    old_catalog = summary["catalog_only_before"]
    new_catalog = summary["catalog_only_enriched"]
    headline = f"{len(evidence)} descriptions enriched across {changed_companies} companies without a paid model call."
    report = f"""# Product Description Enrichment: Verified Results

{headline}

## Before and After

| Measure | Before | After |
| --- | ---: | ---: |
| Strict verified product identities | {len(strict)} | {len(strict)} |
| Descriptions meeting the same functional-evidence heuristic | {summary['functional_descriptions_before']} | {summary['functional_descriptions_after']} |
| Old catalog-only cohort still lacking a substantive explanation | {old_catalog} | {old_catalog-new_catalog} |
| Companies with at least three qualifying descriptions | {sum(c >= 3 for c in companies_before.values())} | {summary['companies_with_at_least_three_descriptions']} |

Within the fixed catalog-only cohort, {new_catalog}/{old_catalog} ({new_catalog/old_catalog:.1%}) now have
source-backed explanations. Other additions improve underdescribed legacy records.
The new quality gate is stricter than the old count of nonempty/approved description
fields; those older approvals are preserved, not silently reclassified in the source.

This layer contains {summary['strict_product_count']} strict products from
{summary['strict_company_count']} companies, not all products in the entire project.
The company coverage audit includes all {summary['universe_company_count']} canonical companies.

## Sources and Method

There are {len(live)} successfully cached new official source URLs in this enrichment
cache, including {sum(r['content_type'] == 'application/pdf' for r in live)} PDF URLs.
Successful old source files are reused; content-hash validation detects corruption.

Extraction uses exact product-bound structured fields, named paragraphs, metadata,
model-table columns, narrowly scoped technical headings, and geometric PDF text
blocks. It preserves up to two source sentences and excludes FAQ questions,
navigation, manual captions, neighboring models and truncated trailing fragments.
Every addition has a source URL, local file, SHA-256 hash, extraction method,
exact quote and product identity context. Vendor performance claims remain vendor
claims; no independent benchmark or numeric accuracy percentage is implied.

## Checks

- {audit['check_count']} independent checks passed, including replay of all {audit['replayed_descriptions']} additions.
- {audit['protected_files_unchanged']} production/release/contract files and {audit['shadow_files_unchanged']} preexisting shadow data files are unchanged.
- Regression suite: {tests.get('test_count', 'not recorded')} tests; status: {tests.get('status', 'not recorded')}.
- Paid model requests: zero. Product identities, human comparable decisions,
  product-to-revenue mappings and numeric revenue estimates were not changed.
- The live and cached enrichment stages were executed. The parent pipeline's
  new stage was integration-tested with isolated fixtures; unrelated full live
  SEC and LLM rebuilds were intentionally not triggered.

## Remaining Gaps

- {summary['descriptions_still_needing_detail']} strict products still fail the stronger description check;
  some already have useful-but-underdescribed legacy text. They are not deleted.
- Only {summary['confirmed_lanes_meeting_three_distinct_descriptions']}/{summary['reported_top_three_lane_count']} reported revenue lanes meet the
  strict three-description target with confirmed memberships and distinct wording.
  This is **not** whole-project revenue-breakdown coverage. Suggested associations
  and broader legacy product catalogs are excluded from that stringent metric.
- The minimum-three goal is now measured and prioritized, not universally achieved.
  Unknown membership requires more evidence; descriptions do not solve mapping by themselves.
- Blocked, missing or invalid-TLS sources remain in the machine queue. No access
  restriction was bypassed. Cached availability is not proof of current sales.
- Specific-product revenue and predictions require separate numeric evidence;
  this change adds neither invented revenue nor new revenue allocation assumptions.

## Inspect or Reproduce

Start with `enriched_product_registry.csv` and its `display_description` field.
Use `company_revenue_lane_coverage.csv` for gaps and `description_retrieval_queue.csv`
for machine follow-up. The executable audit is `description_audit.ipynb`.
See `README.md` for commands, source rules and integration boundaries.
"""
    (output / "REPORT.md").write_text(report, encoding="utf-8")
    nb = nbf.v4.new_notebook()
    nb.metadata["kernelspec"] = {"display_name": "Python 3", "language": "python", "name": "python3"}
    nb.cells = [
        nbf.v4.new_markdown_cell("# Official Product Description Audit\n\n## tl;dr\n" + headline + "\n\nThis is an additive display layer. No product identities, numeric revenues or production files changed."),
        nbf.v4.new_markdown_cell("## Context & Methods\nWe compare the same strict product IDs and apply the same functional-description rule to before/after. Source replay tests traceability, not semantic accuracy.\n\n### Key Assumptions\nOfficial text is attributed source evidence, not an independent performance test. A minimum-three target is not proof of coverage. A product description is not a product-revenue disclosure."),
        nbf.v4.new_code_cell("from pathlib import Path\nimport json, sys\nimport pandas as pd\nROOT = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / 'scripts/enrich_official_product_descriptions.py').exists())\nsys.path.insert(0, str(ROOT / 'scripts'))\nfrom enrich_official_product_descriptions import existing_useful\nOUT = ROOT / 'technology/outputs/continuous_intelligence_v2_shadow/description_enrichment'\nREVENUE = ROOT / 'technology/outputs/product_revenue_intelligence_v2_shadow'"),
        nbf.v4.new_markdown_cell("## Data\nOne row per strict product ID. A separate table tracks one row per canonical company and reported revenue-lane rank."),
        nbf.v4.new_code_cell("before = pd.read_csv(OUT.parent / 'verified_specific_product_registry_llm_guarded.csv', dtype=str, keep_default_na=False)\nafter = pd.read_csv(OUT / 'enriched_product_registry.csv', dtype=str, keep_default_na=False)\nevidence = pd.read_csv(OUT / 'product_description_evidence.csv', dtype=str, keep_default_na=False)\nlanes = pd.read_csv(OUT / 'company_revenue_lane_coverage.csv', dtype=str, keep_default_na=False)\nsummary = json.loads((OUT / 'run_summary.json').read_text())\nassert before.verified_product_id.is_unique and after.verified_product_id.is_unique\npd.testing.assert_frame_equal(before, after[before.columns])\nprint({'products': len(before), 'companies_in_strict_layer': before.ticker.nunique(), 'added_descriptions': len(evidence)})"),
        nbf.v4.new_markdown_cell("## Results\n### Fixed-Cohort Comparison"),
        nbf.v4.new_code_cell("before_useful = before.apply(lambda r: existing_useful(r.to_dict()), axis=1)\nafter_useful = after.display_description_status.eq('functional_evidence_available')\ncatalog = before.description_status.eq('catalog_identity_only_requires_detail_page')\nnew_catalog = catalog & after.description_enriched.eq('true')\nassert int(before_useful.sum()) == summary['functional_descriptions_before']\nassert int(after_useful.sum()) == summary['functional_descriptions_after']\nassert int(new_catalog.sum()) == summary['catalog_only_enriched']\npd.DataFrame({'metric': ['Qualifying descriptions', 'Catalog-only cohort still lacking detail', 'Companies with >=3 qualifying descriptions'], 'before': [int(before_useful.sum()), int(catalog.sum()), int(before.loc[before_useful].groupby('ticker').size().ge(3).sum())], 'after': [int(after_useful.sum()), int(catalog.sum()-new_catalog.sum()), int(after.loc[after_useful].groupby('ticker').size().ge(3).sum())]})"),
        nbf.v4.new_markdown_cell("### Confirmed Membership Only\nIndependently aggregate accepted mappings. Suggested associations never count toward the target."),
        nbf.v4.new_code_cell("mapping = pd.read_csv(REVENUE / 'verified_product_revenue_lane_mapping.csv', dtype=str, keep_default_na=False)\naccepted = mapping[mapping.automation_decision.str.startswith('auto_accepted') & mapping.mapped_revenue_lane_rank.isin(['1','2','3'])]\njoined = accepted[['verified_product_id','mapped_revenue_lane_rank']].merge(after, on='verified_product_id', validate='one_to_one')\nactual = joined.groupby(['ticker','mapped_revenue_lane_rank']).size()\nfor row in lanes.itertuples():\n    assert int(row.confirmed_product_count) == int(actual.get((row.ticker, str(row.lane_rank)), 0))\nprint({'strict_lane_targets_met': int(lanes.status.eq('target_met').sum()), 'reported_lanes': len(lanes), 'unmet_targets': int(lanes.status.eq('target_gap').sum())})"),
        nbf.v4.new_markdown_cell("### Replay Every Added Description\nRe-read original HTML/PDFs, validate hashes and exact fragments, and compare deterministic extraction output. Also recheck protected release, database, comparable and revenue files against the pre-change snapshot."),
        nbf.v4.new_code_cell("from audit_official_product_descriptions import audit\nresult = audit()\nassert result['status'] == 'pass', result\nresult"),
        nbf.v4.new_markdown_cell("### Concrete Examples\nThe source URL and quote in the evidence table are the audit trail. No new numeric revenue is inferred."),
        nbf.v4.new_code_cell("selection = evidence[evidence.product_name.isin(['AOFQ018V10GA1', 'Leo CXL Smart Memory Controllers', 'Ceva-BX1'])]\nselection[['ticker','product_name','display_description','description_source_url','product_lifecycle_status']]"),
        nbf.v4.new_markdown_cell("## Takeaways\nThe repeatable no-paid-model path increases description depth and makes remaining gaps explicit. It does not complete every company or lane, validate every vendor claim, or solve SKU revenue estimation. Use the machine queues for the next evidence pass; keep unresolved cases unresolved."),
    ]
    nbf.validate(nb)
    nbf.write(nb, output / "description_audit.ipynb")
    print(str(output / "REPORT.md"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-tests", action="store_true")
    parser.add_argument("--backend-python", default=sys.executable)
    args = parser.parse_args()
    build_report(backend_python=args.backend_python, test=args.run_tests)
