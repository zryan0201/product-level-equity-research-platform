"""Compare a product expansion with a saved baseline and verify output integrity."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path

from build_continuous_intelligence_v2 import build_protected_manifest
from continuous_intelligence_common import BASE_DIR, CONTINUOUS_OUTPUT_DIR, SERVING_DB_PATH, read_csv, read_json, write_csv, write_json
from official_product_structure import exact_product_phrase
from run_specific_product_llm_verification import build_verified_product_nonregression_audit


def audit_expansion(baseline: Path, output_dir: Path = CONTINUOUS_OUTPUT_DIR) -> dict:
    current = read_csv(output_dir / "verified_specific_product_registry_llm_guarded.csv")
    prior = read_csv(baseline / "verified_specific_product_registry_llm_guarded.csv")
    review = read_csv(output_dir / "specific_product_llm_guarded_review_queue.csv")
    accounted, nonregression = build_verified_product_nonregression_audit(prior, current, review)
    retained_ids = {row["current_verified_product_id"] for row in accounted if row["resolution_status"].startswith("retained")}
    additions = [row for row in current if row["verified_product_id"] not in retained_ids]
    checks = []

    def check(name: str, passed: bool, observed) -> None:
        checks.append({"check": name, "status": "pass" if passed else "fail", "observed": observed})

    ids = [row["verified_product_id"] for row in current]
    check("unique_verified_product_ids", len(ids) == len(set(ids)), len(ids) - len(set(ids)))
    invalid_types = [row["verified_product_id"] for row in current if row.get("entity_type") not in {"model_or_sku", "named_product_or_platform"}]
    check("verified_entity_types_resolved", not invalid_types, invalid_types)
    check("prior_products_have_explicit_disposition", nonregression["unaccounted_missing_count"] == 0, nonregression)
    cache = {}
    invalid_evidence = []
    for row in additions:
        path = Path(row.get("local_evidence_path") or "")
        if not path.is_file():
            invalid_evidence.append((row["verified_product_id"], "missing_source_file"))
            continue
        if path not in cache:
            cache[path] = path.read_text(encoding="utf-8", errors="replace")
        if not exact_product_phrase(row["product_name"], cache[path]):
            invalid_evidence.append((row["verified_product_id"], "canonical_name_not_in_source"))
        if not row.get("ownership_evidence") or row.get("official_source_verified") != "true":
            invalid_evidence.append((row["verified_product_id"], "missing_official_ownership"))
        if not row.get("description") or not row.get("evidence_quote"):
            invalid_evidence.append((row["verified_product_id"], "missing_description_or_quote"))
    check("new_products_have_cached_official_identity_and_description", not invalid_evidence, invalid_evidence)

    prior_protected = read_json(output_dir / "protected_inputs_before.json", {}).get("files", {})
    live_protected = build_protected_manifest(db_path=SERVING_DB_PATH)
    changed = [path for path in set(prior_protected) | set(live_protected) if prior_protected.get(path) != live_protected.get(path)]
    check("live_protected_release_files_unchanged", bool(prior_protected) and not changed, changed)
    revenue_dir = BASE_DIR / "technology/outputs/product_revenue_intelligence_v2_shadow"
    revenue = read_json(revenue_dir / "run_summary.json", {})
    estimates = read_csv(revenue_dir / "product_revenue_estimates.csv")
    estimate_ids = {row.get("verified_product_id") for row in estimates}
    check("revenue_layer_joins_current_products", estimate_ids == set(ids), len(estimate_ids.symmetric_difference(ids)))
    check("revenue_contract_passes", revenue.get("required_failures") == 0, revenue.get("required_failures"))
    contract = read_json(output_dir / "continuous_intelligence_contract_audit.json", {})
    check("continuous_contract_passes", contract.get("required_fail_count") == 0, contract.get("required_fail_count"))

    before_matches = read_csv(baseline / "comparable_candidates_v2.csv")
    after_matches = {row["match_id"]: row for row in read_csv(output_dir / "comparable_candidates_v2.csv")}
    missing_matches = [row["match_id"] for row in before_matches if row["match_id"] not in after_matches]
    changed_locks = [row["match_id"] for row in before_matches if row.get("human_locked") == "true"
                     and any(after_matches.get(row["match_id"], {}).get(key) != row.get(key)
                             for key in ["human_locked", "human_label", "proposed_tier"])]
    check("prior_comparable_edges_retained", not missing_matches, missing_matches)
    check("human_comparable_decisions_unchanged", not changed_locks, changed_locks)

    prior_scenarios = [row for row in read_csv(baseline / "product_revenue_allocation_scenarios.csv")
                       if row.get("row_type") == "verified_specific_product" and row.get("estimated_product_revenue_mid")]
    current_scenarios = {row["verified_product_id"]: row for row in read_csv(revenue_dir / "product_revenue_allocation_scenarios.csv")
                         if row.get("row_type") == "verified_specific_product"}
    resolved_ids = {row["prior_verified_product_id"]: row["current_verified_product_id"] for row in accounted}
    numeric_dispositions = []
    for old in prior_scenarios:
        product_id = resolved_ids.get(old["verified_product_id"], old["verified_product_id"])
        new = current_scenarios.get(product_id, {})
        numeric_dispositions.append({
            "ticker": old["ticker"], "product_name": old["product_name"],
            "prior_verified_product_id": old["verified_product_id"], "current_verified_product_id": product_id,
            "status": "numeric_scenario_retained" if new.get("estimated_product_revenue_mid") else "requires_reverification",
            "prior_scenario_mid": old["estimated_product_revenue_mid"], "current_scenario_mid": new.get("estimated_product_revenue_mid", ""),
            "current_method": new.get("method", ""), "current_validation_status": new.get("validation_status", ""),
        })
    numeric_pending = sum(row["status"] != "numeric_scenario_retained" for row in numeric_dispositions)
    check("prior_numeric_scenarios_retained", numeric_pending == 0, numeric_pending)
    changed_amounts = [row["prior_verified_product_id"] for row in numeric_dispositions if row["current_scenario_mid"]
                       and not math.isclose(float(row["prior_scenario_mid"]), float(row["current_scenario_mid"]), rel_tol=1e-12, abs_tol=0.01)]
    check("catalog_expansion_does_not_reweight_prior_scenario_amounts", not changed_amounts, changed_amounts)

    before_companies = {row["ticker"] for row in prior}
    after_companies = {row["ticker"] for row in current}
    company_rows = []
    for ticker in sorted(before_companies | after_companies):
        n0 = sum(row["ticker"] == ticker for row in prior)
        n1 = sum(row["ticker"] == ticker for row in current)
        company_rows.append({"ticker": ticker, "before_products": n0, "after_products": n1, "change": n1-n0})
    destination = output_dir / "coverage_expansion_20260905"
    destination.mkdir(exist_ok=True)
    write_csv(destination / "new_verified_products.csv", additions, list(current[0]))
    write_csv(destination / "company_coverage_comparison.csv", company_rows, ["ticker", "before_products", "after_products", "change"])
    write_csv(destination / "baseline_product_dispositions.csv", accounted, list(accounted[0]))
    write_csv(destination / "validation_checks.csv", checks, ["check", "status", "observed"])
    write_csv(destination / "prior_numeric_scenario_dispositions.csv", numeric_dispositions, list(numeric_dispositions[0]) if numeric_dispositions else ["ticker", "status"])
    summary = {
        "before_products": len(prior), "after_products": len(current), "net_product_change": len(current)-len(prior),
        "before_companies": len(before_companies), "after_companies": len(after_companies),
        "newly_covered_companies": sorted(after_companies-before_companies),
        "added_identities": len(additions), "nonregression": nonregression,
        "failed_checks": sum(row["status"] == "fail" for row in checks),
        "protected_file_count": len(live_protected),
        "entity_type_counts": dict(Counter(row.get("entity_type", "") for row in current)),
        "description_status_counts": dict(Counter(row.get("description_status", "") for row in current)),
        "new_product_description_status_counts": dict(Counter(row.get("description_status", "") for row in additions)),
        "prior_numeric_scenario_count": len(prior_scenarios), "prior_numeric_scenarios_pending": numeric_pending,
        "prior_numeric_scenario_amount_changes": len(changed_amounts),
        "source_document_count": contract.get("source_document_count"),
        "comparable_count": len(after_matches), "human_lock_count": sum(row.get("human_locked") == "true" for row in after_matches.values()),
        "revenue": {key: revenue.get(key) for key in ["post_llm_auto_mapped_product_count", "allocation_scenario_numeric_count", "official_direct_product_revenue_count", "required_failures", "target_gaps"]},
        "interpretation": "Admission scores are not calibrated accuracy probabilities; coverage increases are not proof of improved precision.",
    }
    write_json(destination / "summary.json", summary)
    notebook = {"nbformat": 4, "nbformat_minor": 5, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}}, "cells": [
        {"cell_type": "markdown", "id": "scope", "metadata": {}, "source": ["# Specific product coverage audit\n", "## Goal and inputs\nCompare the saved pre-expansion baseline with the current shadow outputs, and hash the live protected release files. Company universe: 768; scope: evidence-backed specific products, comparable preservation, and numeric-scenario preservation. No network/API call is made.\n", "## Method and limitations\nExact official-source identity, cached evidence, ID uniqueness, per-company deltas, and regression checks are reproducible. Scores are rule/model admission scores, not measured precision. Named platforms are distinguished from models/SKUs. Numeric allocation scenarios are not disclosed product revenue.\n", "## Checks\nRun the checked-in audit below. Required check failures must be zero. Re-running updates only this audit folder.\n"]},
        {"cell_type": "code", "id": "reproduce", "metadata": {}, "execution_count": None, "outputs": [], "source": [
            "from pathlib import Path\n", "import sys\n", f"project = Path({str(BASE_DIR)!r})\n",
            "sys.path.insert(0, str(project / 'scripts'))\n", "from audit_product_coverage_expansion import audit_expansion\n",
            f"result = audit_expansion(Path({str(baseline.resolve())!r}))\n", "assert result['failed_checks'] == 0, result\n", "result\n"]},
    ]}
    write_json(destination / "coverage_audit.ipynb", notebook)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    args = parser.parse_args()
    result = audit_expansion(args.baseline)
    print(json.dumps(result, indent=2))
    raise SystemExit(1 if result["failed_checks"] else 0)
