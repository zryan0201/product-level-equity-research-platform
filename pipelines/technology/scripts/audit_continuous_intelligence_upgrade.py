"""Audit the continuous-intelligence shadow upgrade and regression protections."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import re
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from continuous_intelligence_common import (
    CONTINUOUS_OUTPUT_DIR,
    SERVING_DB_PATH,
    connect_read_only,
    read_csv,
    read_json,
    safe_float,
    utc_now,
    write_csv,
    write_json,
)
from build_verified_specific_product_layer import known_product_owner_mismatch


AUDIT_FIELDS = [
    "check_id",
    "requirement_type",
    "status",
    "actual",
    "expected",
    "message",
]


def audit_continuous_intelligence_upgrade(
    *,
    output_dir: Path = CONTINUOUS_OUTPUT_DIR,
    db_path: Path = SERVING_DB_PATH,
) -> dict[str, Any]:
    """Run required contract checks and non-blocking target-gap checks."""
    checks: list[dict[str, str]] = []
    with connect_read_only(db_path) as connection:
        integrity = str(connection.execute("PRAGMA integrity_check").fetchone()[0])
        db_counts = {
            "companies": int(connection.execute("SELECT COUNT(*) FROM companies").fetchone()[0]),
            "products": int(connection.execute("SELECT COUNT(*) FROM products").fetchone()[0]),
            "product_matches": int(connection.execute("SELECT COUNT(*) FROM product_matches").fetchone()[0]),
        }
        legacy_match_ids = {
            str(row[0]) for row in connection.execute("SELECT id FROM product_matches").fetchall()
        }

    protected_before = read_json(output_dir / "protected_inputs_before.json", {})
    protected_after = read_json(output_dir / "protected_inputs_after.json", {})
    before_files = protected_before.get("files", {})
    after_files = protected_after.get("files", {})

    sources = read_csv(output_dir / "source_document_registry.csv")
    source_queue = read_csv(output_dir / "source_refresh_queue.csv")
    processed_sources = read_csv(output_dir / "processed_source_refresh_status.csv")
    filing_evidence = read_csv(output_dir / "filing_delta_evidence.csv")
    base_products = read_csv(output_dir / "canonical_product_registry.csv")
    verified_registry_path = output_dir / "canonical_product_registry_verified.csv"
    products = read_csv(verified_registry_path) if verified_registry_path.exists() else base_products
    llm_guarded_path = output_dir / "verified_specific_product_registry_llm_guarded.csv"
    rule_truth_path = output_dir / "verified_specific_product_registry.csv"
    rule_truth = read_csv(rule_truth_path)
    llm_guarded_truth = read_csv(llm_guarded_path)
    overlay_truth_ids = {
        row.get("verified_product_id", "")
        for row in products
        if row.get("entity_class") == "specific_product" and row.get("verified_product_id")
    }
    guarded_truth_ids = {row.get("verified_product_id", "") for row in llm_guarded_truth if row.get("verified_product_id")}
    specific_truth = llm_guarded_truth if guarded_truth_ids and guarded_truth_ids == overlay_truth_ids else rule_truth
    aliases = read_csv(output_dir / "product_alias_registry.csv")
    candidates = read_csv(output_dir / "new_product_candidate_queue.csv")
    scorecard = read_csv(output_dir / "company_information_completeness.csv")
    comparables = read_csv(output_dir / "comparable_candidates_v2.csv")
    discoveries = read_csv(output_dir / "new_comparable_discovery_candidates.csv")
    comparable_queue = read_csv(output_dir / "comparable_active_learning_review_queue.csv")
    evaluation = read_json(output_dir / "comparable_v2_evaluation.json", {})
    specific_coverage = read_csv(output_dir / "specific_product_coverage_by_company.csv")
    filing_product_candidates = read_csv(output_dir / "filing_product_candidate_evidence.csv")
    product_nonregression = read_csv(output_dir / "verified_specific_product_nonregression_audit.csv")
    comparable_tier_drift = read_csv(output_dir / "comparable_incremental_tier_drift_review.csv")

    add_check(checks, "sqlite_integrity", "required", integrity == "ok", integrity, "ok", "Serving database passes SQLite integrity_check.")
    add_check(
        checks,
        "protected_inputs_unchanged",
        "required",
        bool(before_files) and before_files == after_files,
        len(after_files),
        len(before_files),
        "Serving DB, current release, completed final datasets, and completed audits are byte-identical before and after the run.",
    )
    add_check(
        checks,
        "source_registry_unique_ids",
        "required",
        len(sources) > 0 and unique_count(sources, "source_document_id") == len(sources),
        unique_count(sources, "source_document_id"),
        len(sources),
        "Every official source document has one stable versioned ID.",
    )
    add_check(
        checks,
        "source_queue_references_registry",
        "required",
        bool(sources) and {row["source_document_id"] for row in source_queue} <= {row["source_document_id"] for row in sources},
        len(source_queue),
        "all queue IDs in registry",
        "Refresh work is traceable to the source registry.",
    )
    extracted_ids = {
        row["source_document_id"] for row in processed_sources if row.get("status") == "extracted_shadow"
    }
    registry_extracted_ids = {
        row["source_document_id"] for row in sources if row.get("processing_status") == "extracted_shadow"
    }
    evidence_source_ids = {row.get("source_document_id", "") for row in filing_evidence}
    add_check(
        checks,
        "processed_filing_delta_contract",
        "required",
        bool(extracted_ids)
        and extracted_ids <= registry_extracted_ids
        and evidence_source_ids <= extracted_ids
        and all(row.get("source_url", "").startswith("https://www.sec.gov/") for row in filing_evidence),
        f"extracted={len(extracted_ids)}, registry_extracted={len(registry_extracted_ids)}, evidence={len(filing_evidence)}",
        "non-empty extracted set with registry and official-source evidence traceability",
        "A bounded new-filing batch completes download, text extraction, and evidence packet creation end to end.",
    )
    add_check(
        checks,
        "canonical_product_unique_ids",
        "required",
        len(products) > 0 and unique_count(products, "product_id") == len(products),
        unique_count(products, "product_id"),
        len(products),
        "Canonical product IDs are unique across the shadow registry.",
    )
    specific_truth_ids = {row.get("verified_product_id", "") for row in specific_truth if row.get("verified_product_id")}
    overlay_specific = [row for row in products if row.get("entity_class") == "specific_product"]
    overlay_specific_truth_ids = {row.get("verified_product_id", "") for row in overlay_specific if row.get("verified_product_id")}
    add_check(
        checks,
        "verified_specific_product_unique_ids",
        "required",
        bool(specific_truth) and len(specific_truth_ids) == len(specific_truth),
        len(specific_truth_ids),
        len(specific_truth),
        "Every authoritative specific product has one stable company-product identity.",
    )
    missing_truth_evidence = [
        row
        for row in specific_truth
        if row.get("official_text_exact_match") != "true"
        or not row.get("ownership_evidence")
        or not row.get("source_url", "").startswith("http")
        or not row.get("evidence_quote")
        or not row.get("description")
    ]
    add_check(
        checks,
        "verified_specific_product_evidence_contract",
        "required",
        not missing_truth_evidence,
        len(missing_truth_evidence),
        0,
        "Specific-product truth requires official exact text, deterministic ownership, URL, evidence quote, and description.",
    )
    unaccounted_product_regressions = [
        row for row in product_nonregression if row.get("resolution_status") == "unaccounted_missing"
    ]
    add_check(
        checks,
        "verified_specific_product_nonregression_contract",
        "required",
        bool(product_nonregression) and not unaccounted_product_regressions,
        f"baseline={len(product_nonregression)}, unaccounted={len(unaccounted_product_regressions)}",
        "non-empty approved baseline with zero unaccounted product removals",
        "Previously verified products must remain verified, remain as aliases, or receive an explicit guarded-review disposition.",
    )
    llm_alignment_violations = [
        row
        for row in specific_truth
        if row.get("llm_verification_status") and row.get("llm_result_aligned") != "true"
    ]
    add_check(
        checks,
        "llm_specific_product_alignment_guard",
        "required",
        not llm_alignment_violations,
        len(llm_alignment_violations),
        0,
        "LLM-confirmed identities must remain aligned to the exact candidate and its official-source evidence.",
    )
    forbidden_specific_pattern = re.compile(
        r"(?:\bepyc-\d{3}[a-z]\b|\bfips\s*140\b|\baec-q\d+\b|\bso8-fl\b|\b(?:an|pcn|pdf)-?\d+\b)",
        re.I,
    )
    invalid_specific_names = [
        row
        for row in specific_truth
        if forbidden_specific_pattern.search(row.get("product_name", ""))
        or known_product_owner_mismatch(row.get("ticker", ""), row.get("product_name", ""))
    ]
    add_check(
        checks,
        "specific_product_noise_and_owner_guard",
        "required",
        not invalid_specific_names,
        len(invalid_specific_names),
        0,
        "Standards, document IDs, benchmark IDs, package codes, and known third-party products cannot enter truth.",
    )
    add_check(
        checks,
        "verified_canonical_overlay_contract",
        "required",
        bool(overlay_specific)
        and overlay_specific_truth_ids == specific_truth_ids
        and all(row.get("specific_verification_status", "").startswith("verified_high") for row in overlay_specific),
        f"overlay={len(overlay_specific_truth_ids)}, truth={len(specific_truth_ids)}",
        "identical verified product ID sets",
        "Only authoritative truth products retain the specific_product class in the downstream overlay.",
    )
    add_check(
        checks,
        "specific_product_company_coverage_contract",
        "required",
        len(specific_coverage) == db_counts["companies"]
        and unique_count(specific_coverage, "ticker") == db_counts["companies"]
        and all(row.get("next_machine_action") for row in specific_coverage),
        f"rows={len(specific_coverage)}, unique={unique_count(specific_coverage, 'ticker')}",
        db_counts["companies"],
        "Every company has a measured saturation state and a machine-actionable next step.",
    )
    invalid_filing_candidates = [
        row
        for row in filing_product_candidates
        if normalize_for_audit(row.get("product_name", "")) not in normalize_for_audit(row.get("evidence_snippet", ""))
        or not row.get("source_url", "").startswith("https://www.sec.gov/")
        or not row.get("source_document_id")
    ]
    add_check(
        checks,
        "filing_product_candidate_evidence_guard",
        "required",
        not invalid_filing_candidates,
        len(invalid_filing_candidates),
        0,
        "LLM filing candidates remain exact same-packet strings with SEC source traceability before truth adjudication.",
    )
    raw_aliases = [row for row in aliases if row.get("raw_product_row_id")]
    add_check(
        checks,
        "raw_product_alias_complete",
        "required",
        len(raw_aliases) == db_counts["products"] and unique_count(raw_aliases, "raw_product_row_id") == db_counts["products"],
        f"rows={len(raw_aliases)}, unique_raw_ids={unique_count(raw_aliases, 'raw_product_row_id')}",
        db_counts["products"],
        "Every legacy product row maps exactly once to a canonical product; reviewed aliases may exist in addition.",
    )
    active_product_companies = {row["ticker"] for row in products if row.get("active_status") != "possibly_inactive"}
    add_check(
        checks,
        "company_product_registry_coverage",
        "required",
        len(active_product_companies) == db_counts["companies"],
        len(active_product_companies),
        db_counts["companies"],
        "All serving-universe companies remain represented in the product registry.",
    )
    provisional = [row for row in candidates if row.get("proposed_action") == "create_provisional_product"]
    invalid_provisional = [
        row
        for row in provisional
        if not str(row.get("source_url") or "").startswith("http") or safe_float(row.get("evidence_strength")) < 0.80
    ]
    add_check(
        checks,
        "provisional_product_evidence_gate",
        "required",
        not invalid_provisional,
        len(invalid_provisional),
        0,
        "Automatic provisional products require an official URL and evidence strength of at least 0.80.",
    )
    scores = [safe_float(row.get("completeness_score"), -1.0) for row in scorecard]
    add_check(
        checks,
        "completeness_score_bounds",
        "required",
        len(scorecard) == db_counts["companies"] and all(0 <= value <= 100 for value in scores),
        f"rows={len(scorecard)}, min={min(scores, default=-1):.2f}, max={max(scores, default=-1):.2f}",
        f"rows={db_counts['companies']}, range=[0,100]",
        "Completeness scores are available and bounded for the full company universe.",
    )
    comparable_ids = {str(row.get("match_id") or "") for row in comparables}
    add_check(
        checks,
        "comparable_candidate_row_preservation",
        "required",
        legacy_match_ids <= comparable_ids and unique_count(comparables, "match_id") == len(comparables),
        f"rows={len(comparables)}, preserved_legacy={len(legacy_match_ids & comparable_ids)}, unique={unique_count(comparables, 'match_id')}",
        f"all {db_counts['product_matches']} legacy IDs plus unique shadow discoveries",
        "No existing product match is dropped, and discovery candidates remain uniquely identified.",
    )
    forbidden_comparable_drift = [
        row
        for row in comparable_tier_drift
        if row.get("human_locked") == "true" or row.get("keep_boundary_changed") == "true"
    ]
    add_check(
        checks,
        "comparable_incremental_drift_guard",
        "required",
        not forbidden_comparable_drift,
        f"review_rows={len(comparable_tier_drift)}, forbidden={len(forbidden_comparable_drift)}",
        "zero human-locked or keep/reject-boundary drift",
        "Incremental vector-space changes may create review-only tier drift but cannot alter human locks or the keep/reject boundary.",
    )
    add_check(
        checks,
        "new_comparable_discovery_contract",
        "required",
        bool(discoveries)
        and unique_count(discoveries, "match_id") == len(discoveries)
        and all(row.get("ticker") != row.get("peer_ticker") for row in discoveries)
        and all(row.get("promotion_status") == "review_required" for row in discoveries),
        f"rows={len(discoveries)}, unique={unique_count(discoveries, 'match_id')}",
        "non-empty, unique, cross-company, review-only",
        "Graph expansion increases saturation without auto-promoting newly discovered relationships.",
    )
    add_check(
        checks,
        "new_discoveries_integrated_into_reranker",
        "required",
        {row.get("match_id", "") for row in discoveries} <= comparable_ids,
        len({row.get("match_id", "") for row in discoveries} & comparable_ids),
        len(discoveries),
        "Every new discovery receives the same hybrid features, model proposal, and review policy.",
    )
    human_violations = [
        row
        for row in comparables
        if row.get("human_locked") == "true" and row.get("proposed_tier") != row.get("human_label")
    ]
    add_check(
        checks,
        "human_labels_immutable",
        "required",
        not human_violations and any(row.get("human_locked") == "true" for row in comparables),
        len(human_violations),
        0,
        "Human-reviewed labels cannot be overridden by the model.",
    )
    boundary_violations = [
        row
        for row in comparables
        if row.get("human_locked") != "true"
        and ((row.get("baseline_tier") == "reject") != (row.get("proposed_tier") == "reject"))
    ]
    add_check(
        checks,
        "keep_reject_safety_boundary",
        "required",
        not boundary_violations,
        len(boundary_violations),
        0,
        "Unreviewed model proposals cannot silently cross the current keep/reject boundary.",
    )
    add_check(
        checks,
        "group_holdout_no_leakage",
        "required",
        evaluation.get("group_overlap_count") == 0,
        evaluation.get("group_overlap_count", "missing"),
        0,
        "Comparable evaluation splits by company pair, preventing pair leakage.",
    )
    add_check(
        checks,
        "comparable_promotion_target",
        "required",
        evaluation.get("promotion_target_pass") is True,
        evaluation.get("promotion_target_pass", "missing"),
        True,
        "Guardrailed v2 preserves keep/reject F1 while improving tier classification on holdout data.",
    )
    required_review_columns = {"review_id", "match_id", "human_tier", "human_note", "human_evidence_url", "reviewed_at"}
    add_check(
        checks,
        "active_learning_queue_contract",
        "required",
        bool(comparable_queue) and required_review_columns <= set(comparable_queue[0]),
        sorted(set(comparable_queue[0]) & required_review_columns) if comparable_queue else [],
        sorted(required_review_columns),
        "Comparable review decisions can be re-imported as durable supervision.",
    )

    average_completeness = sum(scores) / max(len(scores), 1)
    add_check(
        checks,
        "average_information_completeness_target",
        "target",
        average_completeness >= 80.0,
        f"{average_completeness:.2f}",
        ">=80.00",
        "A target gap is recorded without invalidating the stable shadow baseline.",
    )
    specific_count = sum(row.get("entity_class") == "specific_product" for row in products if row.get("active_status") != "possibly_inactive")
    active_count = sum(row.get("active_status") != "possibly_inactive" for row in products)
    specific_share = specific_count / max(active_count, 1)
    add_check(
        checks,
        "specific_product_entity_share_target",
        "target",
        specific_share >= 0.20,
        f"{specific_share:.4f}",
        ">=0.2000",
        "Named lines and categories remain useful, but product-level saturation should continue to rise.",
    )
    verified_company_count = len({row.get("ticker", "") for row in specific_truth if row.get("ticker")})
    add_check(
        checks,
        "verified_specific_product_company_coverage_target",
        "target",
        verified_company_count / max(db_counts["companies"], 1) >= 0.50,
        f"{verified_company_count}/{db_counts['companies']}",
        ">=50%",
        "Coverage is measured separately from truth quality so saturation can rise without weakening evidence gates.",
    )
    add_check(
        checks,
        "comparable_macro_f1_lift_target",
        "target",
        safe_float(evaluation.get("macro_f1_lift")) > 0,
        evaluation.get("macro_f1_lift", "missing"),
        ">0",
        "The guarded model should improve five-tier classification over the rule baseline.",
    )

    required_fail_count = sum(row["requirement_type"] == "required" and row["status"] == "fail" for row in checks)
    target_gap_count = sum(row["requirement_type"] == "target" and row["status"] == "gap" for row in checks)
    summary = {
        "status": "pass" if required_fail_count == 0 else "fail",
        "generated_at": utc_now(),
        "required_fail_count": required_fail_count,
        "required_pass_count": sum(row["requirement_type"] == "required" and row["status"] == "pass" for row in checks),
        "target_gap_count": target_gap_count,
        "check_count": len(checks),
        "database_counts": db_counts,
        "source_document_count": len(sources),
        "source_refresh_queue_count": len(source_queue),
        "processed_filing_count": len(extracted_ids),
        "filing_delta_evidence_count": len(filing_evidence),
        "canonical_product_count": active_count,
        "verified_specific_product_count": len(specific_truth),
        "verified_specific_product_company_count": verified_company_count,
        "comparable_candidate_count": len(comparables),
        "new_comparable_discovery_count": len(discoveries),
        "average_completeness_score": round(average_completeness, 2),
        "promotion_allowed": required_fail_count == 0,
        "promotion_scope": "shadow outputs only; production promotion remains an explicit separate command",
    }
    write_csv(output_dir / "continuous_intelligence_contract_audit.csv", checks, AUDIT_FIELDS)
    write_json(output_dir / "continuous_intelligence_contract_audit.json", summary)
    return summary


def add_check(
    checks: list[dict[str, str]],
    check_id: str,
    requirement_type: str,
    passed: bool,
    actual: Any,
    expected: Any,
    message: str,
) -> None:
    checks.append(
        {
            "check_id": check_id,
            "requirement_type": requirement_type,
            "status": "pass" if passed else "fail" if requirement_type == "required" else "gap",
            "actual": str(actual),
            "expected": str(expected),
            "message": message,
        }
    )


def unique_count(rows: list[dict[str, str]], key: str) -> int:
    return len({row.get(key, "") for row in rows if row.get(key, "")})


def normalize_for_audit(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=CONTINUOUS_OUTPUT_DIR)
    parser.add_argument("--db-path", type=Path, default=SERVING_DB_PATH)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = audit_continuous_intelligence_upgrade(output_dir=args.output_dir, db_path=args.db_path)
    print("Continuous-intelligence audit complete.")
    print(summary)


if __name__ == "__main__":
    main()
