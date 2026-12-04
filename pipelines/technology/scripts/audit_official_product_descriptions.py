"""Replay source extraction and check the description sidecar against its baseline."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path

from continuous_intelligence_common import CONTINUOUS_OUTPUT_DIR, read_csv, read_json, sha256_file, utc_now, write_csv, write_json
from enrich_official_product_descriptions import existing_useful, REVENUE_DIR
from official_product_descriptions import parse_official_html, parse_official_pdf, same_official_host
from official_product_structure import product_text


def audit(*, shadow_dir: Path = CONTINUOUS_OUTPUT_DIR, baseline_path: Path | None = None,
          revenue_dir: Path = REVENUE_DIR) -> dict:
    output = shadow_dir / "description_enrichment"
    baseline_path = baseline_path or output / "baseline_20260906.json"
    baseline = read_json(baseline_path)
    strict = read_csv(shadow_dir / "verified_specific_product_registry_llm_guarded.csv")
    enriched = read_csv(output / "enriched_product_registry.csv")
    evidence = read_csv(output / "product_description_evidence.csv")
    summary = read_json(output / "run_summary.json")
    originals = {r["verified_product_id"]: r for r in strict}
    names = defaultdict(list)
    for row in strict:
        names[row["ticker"]].append(row["product_name"])
    checks = []

    def check(name, passed, details=""):
        checks.append({"check": name, "status": "pass" if passed else "fail", "details": str(details)})

    check("identity_set_unchanged_and_unique", len(enriched) == len(originals) == len({r["verified_product_id"] for r in enriched})
          and set(originals) == {r["verified_product_id"] for r in enriched})
    check("all_original_columns_unchanged", all(all(row.get(k) == v for k, v in originals.get(row["verified_product_id"], {}).items()) for row in enriched))
    check("accepted_evidence_unique", len(evidence) == len({r["verified_product_id"] for r in evidence}))
    replay_failures, source_failures = [], []
    for row in evidence:
        original = originals[row["verified_product_id"]]
        path = Path(row["description_source_path"])
        if not (path.is_file() and sha256_file(path) == row["description_source_sha256"]
                and same_official_host(row["description_source_url"], original["source_url"])):
            source_failures.append(row["verified_product_id"])
            continue
        parsed = (parse_official_pdf(path, row["product_name"]) if path.suffix.lower() == ".pdf"
                  else parse_official_html(path.read_bytes(), row["product_name"], row["description_source_url"], tuple(names[row["ticker"]])))
        fragments = json.loads(row["description_evidence_fragments"])
        if (not fragments or not all(product_text(part) in product_text(parsed.get("text", "")) for part in fragments)
                or parsed.get("best", {}).get("functional_description") != row["display_description"]):
            replay_failures.append(row["verified_product_id"])
    check("official_source_paths_and_content_hashes", not source_failures, source_failures)
    check("exact_extraction_replays_and_quotes_exist", not replay_failures, replay_failures)
    check("enriched_descriptions_have_evidence_rows", {r["verified_product_id"] for r in enriched if r["description_enriched"] == "true"}
          == {r["verified_product_id"] for r in evidence})
    check("functional_before_count_matches", sum(existing_useful(r) for r in strict) == summary["functional_descriptions_before"])
    after = sum(r["display_description_status"] == "functional_evidence_available" for r in enriched)
    check("functional_after_count_matches", after == summary["functional_descriptions_after"])
    check("catalog_improvement_count_matches", sum(originals[r["verified_product_id"]]["description_status"] == "catalog_identity_only_requires_detail_page" for r in evidence)
          == summary["catalog_only_enriched"])
    company_rows = read_csv(output / "company_description_coverage.csv")
    check("company_coverage_unique", len(company_rows) == len({r["ticker"] for r in company_rows}) == summary["universe_company_count"])
    lane_rows = read_csv(output / "company_revenue_lane_coverage.csv")
    check("lane_coverage_unique", len(lane_rows) == len({(r["ticker"], r["lane_rank"]) for r in lane_rows}))
    check("three_description_target_not_invented", all(int(r["minimum_gap"]) == max(0, 3 - int(r["distinct_description_fingerprints"])) for r in lane_rows))
    mappings = read_csv(revenue_dir / "verified_product_revenue_lane_mapping.csv")
    accepted_ids = {r["verified_product_id"] for r in mappings if r["automation_decision"].startswith("auto_accepted") and r.get("mapped_revenue_lane_rank") in {"1", "2", "3"}}
    check("only_accepted_memberships_count_toward_lanes", sum(int(r["confirmed_product_count"]) for r in lane_rows) <= len(accepted_ids))
    protected_failures = []
    for path, info in baseline.get("protected_files", {}).items():
        if not Path(path).is_file() or sha256_file(Path(path)) != info["sha256"]:
            protected_failures.append(path)
    shadow_failures = []
    for path, digest in baseline.get("shadow_files", {}).items():
        if not Path(path).is_file() or sha256_file(Path(path)) != digest:
            shadow_failures.append(path)
    check("production_release_and_contracts_unchanged", bool(baseline.get("protected_files")) and not protected_failures, protected_failures)
    check("strict_comparables_and_revenue_shadow_files_unchanged", bool(baseline.get("shadow_files")) and not shadow_failures, shadow_failures)
    check("paid_api_calls_zero", summary["paid_llm_requests"] == 0)
    check("stage_validation_passed", summary["required_fail_count"] == 0)
    write_csv(output / "independent_validation_report.csv", checks, ["check", "status", "details"])
    result = {"status": "pass" if all(r["status"] == "pass" for r in checks) else "fail",
              "completed_at": utc_now(), "check_count": len(checks), "fail_count": sum(r["status"] == "fail" for r in checks),
              "replayed_descriptions": len(evidence), "protected_files_unchanged": len(baseline.get("protected_files", {})) - len(protected_failures),
              "shadow_files_unchanged": len(baseline.get("shadow_files", {})) - len(shadow_failures),
              "semantic_accuracy_not_estimated": True}
    write_json(output / "independent_audit_summary.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shadow-dir", type=Path, default=CONTINUOUS_OUTPUT_DIR)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--revenue-dir", type=Path, default=REVENUE_DIR)
    args = parser.parse_args()
    result = audit(shadow_dir=args.shadow_dir, baseline_path=args.baseline, revenue_dir=args.revenue_dir)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["status"] == "pass" else 1)
