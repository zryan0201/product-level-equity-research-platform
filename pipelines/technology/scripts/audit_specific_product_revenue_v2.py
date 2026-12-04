"""Read-only evidence audit plus isolated legacy compatibility and regression checks."""

import argparse
from collections import Counter
from decimal import Decimal
from pathlib import Path
import sys

from bs4 import BeautifulSoup

from continuous_intelligence_common import BASE_DIR, SERVING_DB_PATH, read_csv, read_json
from build_specific_product_revenue_v2 import DEFAULT_REVENUE, CONFIG, export
from build_continuous_intelligence_v2 import build_protected_manifest
from resolve_revenue_company_identity import resolve_identities

sys.path.insert(0, str(BASE_DIR / "product_revenue_pipeline/src"))
from product_revenue.specific_product_revenue_evidence import (
    build_specific_revenue_evidence, digest, observation_key, replay_xbrl_fact, source_document, write_json, write_csv,
)


def audit(output, run_tests=False, backend_python=sys.executable):
    rows = read_csv(output / "product_revenue_observations_with_scope.csv")
    base = read_json(output / "protected_baseline.json")
    resolved, _ = resolve_identities(read_csv(DEFAULT_REVENUE / "canonical_company_universe.csv"), BASE_DIR / "data/raw/sec")
    companies = {r["ticker"]: r for r in resolved}
    input_companies = {r["ticker"]: r for r in read_csv(output / "inputs/canonical_company_universe.csv")}
    identity_evidence = read_csv(output / "inputs/company_identity_resolution.csv")
    results, soups, text_cache = [], {}, {}
    for row in rows:
        try:
            path = Path(row["source_path"])
            assert digest(path) == row["source_sha256"], "source hash changed"
            if row["xbrl_context"]:
                if path not in soups:
                    soups[path] = BeautifulSoup(path.read_text(errors="replace"), "html.parser")
                fact = {"context_id": row["xbrl_context"], "period_start": row["period_start"], "period_end": row["period_end"],
                    "axis_name": row["xbrl_axis"], "member_name": row["xbrl_member"], "period_type": row["period_type"],
                    "xbrl_concept": row["xbrl_concept"], "revenue_amount": row["revenue_amount"],
                    "company_total_revenue": row["company_period_total"], "sec_cik": companies[row["ticker"]]["sec_cik"]}
                evidence = replay_xbrl_fact(fact, soups[path])
                assert evidence["source_quote"] == row["source_quote"], "numeric row quote mismatch"
            else:
                if path not in text_cache:
                    text_cache[path] = source_document(path)[1]
                assert row["source_quote"] in text_cache[path], "quote not found in raw source"
            assert row["company_scope_status"] == companies[row["ticker"]].get("effective_scope_status", "")
            assert row["additivity"] == "not_additive_across_reporting_scopes"
            assert row["forecast_eligible"] == "no"
            assert not (row["revenue_amount"] and row["reported_lower_bound"])
            results.append({"observation_id": row["observation_id"], "status": "pass", "error": ""})
        except (AssertionError, ValueError, OSError, KeyError) as error:
            results.append({"observation_id": row["observation_id"], "status": "fail", "error": str(error)})
    export(output / "source_replay_audit.csv", results)
    reference = []
    for case in read_json(CONFIG / "named_revenue_reference_checks.json")["cases"]:
        matched = [r for r in rows if all(r[k] == case[k] for k in ["scope_id", "period_start", "period_end"])]
        passed = len(matched) == 1 and matched[0]["granularity"] == case["grain"] and Decimal(matched[0][case["field"]]) == Decimal(case["expected"])
        reference.append({**case, "status": "pass" if passed else "fail"})
    export(output / "reference_case_checks.csv", reference)
    legacy_dir = output / "legacy_compatibility_check"
    old_path = DEFAULT_REVENUE / "specific_product_revenue_evidence"
    manifest = read_csv(old_path / "source_manifest.csv")
    write_csv(legacy_dir / "source_manifest.csv", manifest, list(manifest[0]))
    legacy_result = build_specific_revenue_evidence(output_dir=legacy_dir)
    old_rows = read_csv(old_path / "specific_product_revenue_observations.csv")
    compatibility_rows = read_csv(legacy_dir / "specific_product_revenue_observations.csv")
    fields = ["scope_id", "period_start", "period_end", "sales_scope", "geography", "customer_scope", "revenue_amount", "reported_lower_bound"]
    key = lambda r: tuple(r[k] for k in fields)
    old, new, compat = set(map(key, old_rows)), set(map(key, rows)), set(map(key, compatibility_rows))
    predecessors = {p: read_csv(Path(p)) for p in base["files"] if Path(p).name == "product_revenue_observations_with_scope.csv"}
    repeat_dir = output / "repeatability_check"
    current_manifest = read_csv(output / "source_manifest.csv")
    write_csv(repeat_dir / "source_manifest.csv", current_manifest, list(current_manifest[0]))
    repeat = build_specific_revenue_evidence(revenue_dir=output / "inputs", output_dir=repeat_dir,
        scope_config=output / "inputs/scopes.json", source_config=output / "inputs/sources.json")
    repeat_files = ["specific_product_revenue_observations.csv", "numeric_source_evidence.csv",
                    "product_revenue_links.csv", "specific_revenue_research_queue.csv", "numeric_evidence_issues.csv"]
    checks = {
        "all_source_replay_checks_pass": all(r["status"] == "pass" for r in results),
        "reference_cases_pass": all(r["status"] == "pass" for r in reference),
        "no_old_observations_lost_or_changed": old.issubset(new),
        "all_seed_release_observations_retained": all(set(map(key, prior)).issubset(new) for prior in predecessors.values()),
        "resolved_issuer_snapshot_matches_official_identity": set(companies) == set(input_companies) and all(
            r["sec_cik"] == input_companies[t]["sec_cik"] for t, r in companies.items()),
        "identity_evidence_hashes_unchanged": all(digest(Path(r[field])) == r[sha] for r in identity_evidence
            for field, sha in [("ticker_source_path", "ticker_source_sha256"), ("submissions_path", "submissions_sha256")]),
        "legacy_builder_results_unchanged": old == compat and legacy_result["required_failures"] == 0,
        "isolated_cached_rerun_byte_identical": repeat["required_failures"] == 0 and all(digest(output / f) == digest(repeat_dir / f) for f in repeat_files),
        "unique_business_keys": len(rows) == len({observation_key(r) for r in rows}),
        "protected_files_unchanged": all(Path(p).exists() and digest(Path(p)) == h for p, h in base["files"].items()),
        "production_manifest_unchanged": base["production"] == build_protected_manifest(db_path=SERVING_DB_PATH),
        "main_required_checks_pass": read_json(output / "run_summary.json")["required_failures"] == 0,
        "full_company_universe_accounted_for": len(read_csv(output / "company_revenue_coverage.csv")) == len(companies),
        "no_automatic_child_inheritance": all(r["inherit_numeric_to_children"] == "no" for r in read_csv(output / "product_revenue_identity_links.csv")),
    }
    if run_tests:
        from build_product_description_report import run_regressions
        run_regressions(output, backend_python)
    audited_files = ["product_revenue_observations_with_scope.csv", "product_revenue_identity_links.csv", "inputs/scopes.json",
                     "inputs/canonical_company_universe.csv", "inputs/company_identity_resolution.csv"]
    summary = {"status": "pass" if all(checks.values()) else "fail", "checks": checks,
        "audited_file_sha256": {f: digest(output / f) for f in audited_files if (output / f).exists()},
        "source_observations_replayed": len(rows), "reference_cases_checked": len(reference),
        "protected_production_files": len(base["production"]), "protected_additional_files": len(base["files"]),
        "legacy_observations_reproduced": len(compatibility_rows),
        "seed_release_observations_checked": {p: len(prior) for p, prior in predecessors.items()},
        "company_counts_by_scope_status": dict(Counter(status for ticker, status in {(r["ticker"], r["company_scope_status"]) for r in rows})),
        "evaluation_caveat": "Source replay and known reference cases verify implementation and provenance, not independently measured market-wide factual precision or recall."}
    write_json(output / "independent_audit_summary.json", summary)
    print(summary)
    if summary["status"] != "pass":
        raise RuntimeError("Revenue audit failed")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_REVENUE / "specific_product_revenue_v2")
    parser.add_argument("--run-tests", action="store_true")
    parser.add_argument("--backend-python", default=sys.executable)
    args = parser.parse_args()
    audit(args.output_dir, args.run_tests, args.backend_python)
