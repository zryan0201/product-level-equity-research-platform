"""Audit granularity alignment across completed Technology Hardware subsectors."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from icb_technology_taxonomy import BASE_DIR

SECTOR_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
)
OUTPUTS_DIR = SECTOR_DIR / "outputs"
FRONTEND_DIR = OUTPUTS_DIR / "frontend_standardized_current"

SUBSECTORS = [
    {
        "code": "10102010",
        "label": "Semiconductors",
        "dir": SECTOR_DIR / "subsectors" / "10102010_semiconductors",
        "final_csv_name": "semiconductors_final_all_data.csv",
    },
    {
        "code": "10102015",
        "label": "Electronic Components",
        "dir": SECTOR_DIR / "subsectors" / "10102015_electronic_components",
        "final_csv_name": "electronic_components_final_all_data.csv",
    },
    {
        "code": "10102020",
        "label": "Production Technology Equipment",
        "dir": SECTOR_DIR / "subsectors" / "10102020_production_technology_equipment",
        "final_csv_name": "production_technology_equipment_final_all_data.csv",
    },
    {
        "code": "10102030",
        "label": "Computer Hardware",
        "dir": SECTOR_DIR / "subsectors" / "10102030_computer_hardware",
        "final_csv_name": "computer_hardware_final_all_data.csv",
    },
    {
        "code": "10102035",
        "label": "Electronic Office Equipment",
        "dir": SECTOR_DIR / "subsectors" / "10102035_electronic_office_equipment",
        "final_csv_name": "electronic_office_equipment_final_all_data.csv",
    },
]

SUMMARY_FIELDS = [
    "subsector_code",
    "subsector_label",
    "alignment_status",
    "company_count",
    "field_count",
    "field_schema_matches_reference",
    "contract_status",
    "required_fail_count",
    "target_gap_count",
    "llm_executed_rate",
    "filing_reasoning_completed_rate",
    "source_1_name_coverage",
    "source_1_revenue_coverage",
    "source_3_name_coverage",
    "manual_revenue_override_rate",
    "named_product_coverage",
    "product_entity_coverage",
    "specific_product_entity_coverage",
    "model_or_sku_entity_coverage",
    "clean_description_rate",
    "product_comparable_company_coverage",
    "entity_comparable_company_coverage",
    "avg_entity_peer_coverage_rate",
    "source_trace_complete_rate",
    "manual_reviewed_rate",
    "active_core_rate",
    "active_reference_rate",
    "smart_review_non_low_count",
    "notes",
]

CHECK_FIELDS = [
    "subsector_code",
    "subsector_label",
    "check_id",
    "severity",
    "status",
    "value",
    "threshold",
    "details",
]


def audit_alignment() -> dict[str, Any]:
    """Build granularity alignment audit outputs."""
    contract_by_code = load_contract_summary()
    quality_by_code = load_quality_dashboard()
    final_rows_by_code = {config["code"]: load_final_rows(config) for config in SUBSECTORS}
    reference_fields = list(final_rows_by_code[SUBSECTORS[0]["code"]][0].keys())

    summaries = []
    checks = []
    for config in SUBSECTORS:
        rows = final_rows_by_code[config["code"]]
        quality = quality_by_code.get(config["code"], {})
        contract = contract_by_code.get(config["code"], {})
        summary, subsector_checks = summarize_subsector(
            config,
            rows,
            reference_fields,
            contract,
            quality,
        )
        summaries.append(summary)
        checks.extend(subsector_checks)

    frontend_summary = load_frontend_summary()
    global_checks = build_global_checks(frontend_summary)
    checks.extend(global_checks)

    write_csv(OUTPUTS_DIR / "completed_subsector_granularity_alignment_summary.csv", summaries, SUMMARY_FIELDS)
    write_csv(OUTPUTS_DIR / "completed_subsector_granularity_alignment_checks.csv", checks, CHECK_FIELDS)
    payload = {
        "audit_id": "technology_hardware_completed_subsector_granularity_alignment_v1",
        "status": "pass" if all(check["status"] == "pass" for check in checks if check["severity"] == "required") else "fail",
        "subsector_count": len(SUBSECTORS),
        "summary_path": str((OUTPUTS_DIR / "completed_subsector_granularity_alignment_summary.csv").relative_to(BASE_DIR)),
        "checks_path": str((OUTPUTS_DIR / "completed_subsector_granularity_alignment_checks.csv").relative_to(BASE_DIR)),
        "required_fail_count": sum(1 for check in checks if check["severity"] == "required" and check["status"] != "pass"),
        "target_gap_count": sum(1 for check in checks if check["severity"] == "target" and check["status"] != "pass"),
        "summaries": summaries,
        "checks": checks,
    }
    write_json(OUTPUTS_DIR / "completed_subsector_granularity_alignment_audit.json", payload)
    return payload


def summarize_subsector(
    config: dict[str, Any],
    rows: list[dict[str, str]],
    reference_fields: list[str],
    contract: dict[str, str],
    quality: dict[str, str],
) -> tuple[dict[str, str], list[dict[str, str]]]:
    """Return one subsector summary and check rows."""
    count = len(rows)
    fields = list(rows[0].keys()) if rows else []
    source_1_name_rate = rate(sum(bool(row.get("source_1_name")) for row in rows), count)
    source_1_revenue_rate = rate(sum(bool(row.get("source_1_revenue")) for row in rows), count)
    source_3_name_rate = rate(sum(bool(row.get("source_3_name")) for row in rows), count)
    manual_revenue_override_rate = rate(sum(bool(row.get("manual_revenue_override_status")) for row in rows), count)
    named_product_rate = rate(sum(safe_int(row.get("named_product_count")) > 0 for row in rows), count)
    product_entity_rate = rate(sum(safe_int(row.get("product_entity_count")) > 0 for row in rows), count)
    specific_entity_rate = rate(sum(safe_int(row.get("specific_product_entity_count")) > 0 for row in rows), count)
    model_or_sku_rate = rate(sum(safe_int(row.get("model_or_sku_entity_count")) > 0 for row in rows), count)
    clean_description_rate = rate(
        sum(row.get("product_entity_description_quality") == "clean_one_sentence_descriptions_available" for row in rows),
        count,
    )
    comparable_scope_rows = [row for row in rows if is_active_comparable_scope(row)]
    comparable_scope_count = len(comparable_scope_rows)
    product_comparable_rate = rate(
        sum(safe_int(row.get("product_comparable_valid_peer_product_count")) > 0 for row in comparable_scope_rows),
        comparable_scope_count,
    )
    entity_comparable_rate = rate(
        sum(safe_int(row.get("product_entity_comparable_valid_peer_entity_count")) > 0 for row in comparable_scope_rows),
        comparable_scope_count,
    )
    llm_rate = rate(sum(row.get("llm_revenue_reasoning_result_status") == "executed" for row in rows), count)
    filing_reasoning_rate = rate(sum(filing_reasoning_completed(row) for row in rows), count)
    manual_reviewed_rate = rate(sum(bool(row.get("manual_accuracy_review_status")) for row in rows), count)
    active_core_rate = rate(
        sum(row.get("effective_scope_status") in {"machine_classification_unreviewed", "current_subsector_validated"} for row in rows),
        count,
    )
    active_reference_rate = rate(sum(row.get("effective_scope_status") == "current_subsector_adjacent_reference" for row in rows), count)
    smart_review_non_low_count = sum(row.get("smart_review_priority") in {"critical", "high", "medium"} for row in rows)
    source_trace_complete_rate = safe_float(quality.get("source_trace_complete_rate"))
    avg_entity_peer_coverage_rate = safe_float(quality.get("avg_entity_peer_coverage_rate"))

    checks = [
        check(config, "schema:field_count", "required", len(fields) == len(reference_fields), len(fields), len(reference_fields), "Final CSV field count must match the reference subsector."),
        check(config, "schema:field_names", "required", fields == reference_fields, str(fields == reference_fields).lower(), "true", "Final CSV field names/order must match the reference subsector."),
        check(config, "contract:required_fail_count", "required", safe_int(contract.get("required_fail_count")) == 0, contract.get("required_fail_count", ""), "0", "Completed-subsector contract required checks must pass."),
        check(config, "contract:target_gap_count", "required", safe_int(contract.get("target_gap_count")) == 0, contract.get("target_gap_count", ""), "0", "Completed-subsector target checks must pass for submission-ready status."),
        check(config, "filing_reasoning:completed_rate", "required", filing_reasoning_rate >= 1.0, f"{filing_reasoning_rate:.4f}", "1.0000", "All companies should have completed filing/revenue reasoning through LLM execution or reviewed manual backfill."),
        check(config, "revenue:source_1_name_coverage", "required", source_1_name_rate >= 1.0, f"{source_1_name_rate:.4f}", "1.0000", "Every row needs at least one revenue source name."),
        check(config, "product:named_product_coverage", "required", named_product_rate >= 1.0, f"{named_product_rate:.4f}", "1.0000", "Every row needs named product/family coverage."),
        check(config, "entity:product_entity_coverage", "required", product_entity_rate >= 1.0, f"{product_entity_rate:.4f}", "1.0000", "Every row needs product entity coverage."),
        check(config, "entity:specific_product_entity_coverage", "target", specific_entity_rate >= 0.80, f"{specific_entity_rate:.4f}", "0.8000", "At least 80% of rows should have model/SKU or named-platform entities."),
        check(config, "entity:clean_description_rate", "target", clean_description_rate >= 1.0, f"{clean_description_rate:.4f}", "1.0000", "Product entity descriptions should be cleaned for frontend display."),
        check(config, "comparable:active_product_company_coverage", "target", product_comparable_rate >= 0.80, f"{product_comparable_rate:.4f}", "0.8000", f"Most active/core comparable-scope companies should have valid product peer candidates. denominator={comparable_scope_count}"),
        check(config, "comparable:active_entity_company_coverage", "target", entity_comparable_rate >= 0.80, f"{entity_comparable_rate:.4f}", "0.8000", f"Most active/core comparable-scope companies should have valid entity peer candidates. denominator={comparable_scope_count}"),
        check(config, "trace:source_trace_complete_rate", "target", source_trace_complete_rate >= 0.90, f"{source_trace_complete_rate:.4f}", "0.9000", "Product entity source trace should be at least 90% complete."),
    ]
    required_failed = any(item["severity"] == "required" and item["status"] != "pass" for item in checks)
    target_failed = any(item["severity"] == "target" and item["status"] != "pass" for item in checks)
    status = "pass_required_and_targets"
    if required_failed:
        status = "fail_required"
    elif target_failed:
        status = "pass_required_with_target_gaps"

    notes = []
    if config["code"] == "10102035":
        notes.append("Aligned after manual review import; MSN and VNT are adjacent/reference, not core display anchors.")
    if manual_reviewed_rate < 1:
        notes.append("Some rows remain machine-classified; this is allowed but should be tracked for future manual review.")
    if source_trace_complete_rate < 0.95:
        notes.append("Source-trace coverage is above threshold but lower than stronger peers.")

    summary = {
        "subsector_code": config["code"],
        "subsector_label": config["label"],
        "alignment_status": status,
        "company_count": str(count),
        "field_count": str(len(fields)),
        "field_schema_matches_reference": str(fields == reference_fields).lower(),
        "contract_status": contract.get("contract_status", ""),
        "required_fail_count": contract.get("required_fail_count", ""),
        "target_gap_count": contract.get("target_gap_count", ""),
        "llm_executed_rate": f"{llm_rate:.4f}",
        "filing_reasoning_completed_rate": f"{filing_reasoning_rate:.4f}",
        "source_1_name_coverage": f"{source_1_name_rate:.4f}",
        "source_1_revenue_coverage": f"{source_1_revenue_rate:.4f}",
        "source_3_name_coverage": f"{source_3_name_rate:.4f}",
        "manual_revenue_override_rate": f"{manual_revenue_override_rate:.4f}",
        "named_product_coverage": f"{named_product_rate:.4f}",
        "product_entity_coverage": f"{product_entity_rate:.4f}",
        "specific_product_entity_coverage": f"{specific_entity_rate:.4f}",
        "model_or_sku_entity_coverage": f"{model_or_sku_rate:.4f}",
        "clean_description_rate": f"{clean_description_rate:.4f}",
        "product_comparable_company_coverage": f"{product_comparable_rate:.4f}",
        "entity_comparable_company_coverage": f"{entity_comparable_rate:.4f}",
        "avg_entity_peer_coverage_rate": f"{avg_entity_peer_coverage_rate:.4f}",
        "source_trace_complete_rate": f"{source_trace_complete_rate:.4f}",
        "manual_reviewed_rate": f"{manual_reviewed_rate:.4f}",
        "active_core_rate": f"{active_core_rate:.4f}",
        "active_reference_rate": f"{active_reference_rate:.4f}",
        "smart_review_non_low_count": str(smart_review_non_low_count),
        "notes": " | ".join(notes),
    }
    return summary, checks


def build_global_checks(frontend_summary: dict[str, Any]) -> list[dict[str, str]]:
    """Return global frontend checks."""
    display = frontend_summary.get("display_policy", {})
    cleaning = frontend_summary.get("description_cleaning", {})
    config = {"code": "GLOBAL", "label": "Technology Hardware Completed Subsector Universe"}
    return [
        check(config, "frontend:display_policy_gap_count", "required", safe_int(display.get("display_policy_gap_count")) == 0, display.get("display_policy_gap_count", ""), "0", "Frontend display policy must not have unresolved gaps."),
        check(config, "frontend:company_description_artifacts_after", "required", safe_int(cleaning.get("company_rows_with_artifacts_after")) == 0, cleaning.get("company_rows_with_artifacts_after", ""), "0", "Company display descriptions must be cleaned."),
        check(config, "frontend:product_comparable_artifacts_after", "required", safe_int(cleaning.get("product_comparable_rows_with_remaining_artifacts")) == 0, cleaning.get("product_comparable_rows_with_remaining_artifacts", ""), "0", "Product comparable display strings must be cleaned."),
        check(config, "frontend:entity_comparable_artifacts_after", "required", safe_int(cleaning.get("entity_comparable_rows_with_remaining_artifacts")) == 0, cleaning.get("entity_comparable_rows_with_remaining_artifacts", ""), "0", "Entity comparable display strings must be cleaned."),
    ]


def is_active_comparable_scope(row: dict[str, str]) -> bool:
    """Return whether row should count toward active comparable coverage."""
    return row.get("effective_scope_status") in {
        "machine_classification_unreviewed",
        "current_subsector_validated",
        "reclassify_to_technology_hardware_subsector",
    }


def filing_reasoning_completed(row: dict[str, str]) -> bool:
    """Return whether filing/revenue reasoning is complete without masking raw LLM status."""
    status = row.get("filing_reasoning_coverage_status", "")
    if status:
        return status == "completed"
    return row.get("llm_revenue_reasoning_result_status") == "executed"


def check(
    config: dict[str, str],
    check_id: str,
    severity: str,
    passed: bool,
    value: Any,
    threshold: Any,
    details: str,
) -> dict[str, str]:
    """Build one check row."""
    return {
        "subsector_code": config["code"],
        "subsector_label": config["label"],
        "check_id": check_id,
        "severity": severity,
        "status": "pass" if passed else "gap",
        "value": str(value),
        "threshold": str(threshold),
        "details": details,
    }


def load_final_rows(config: dict[str, Any]) -> list[dict[str, str]]:
    """Load final CSV rows for one subsector."""
    return load_csv(config["dir"] / "outputs" / config["final_csv_name"])


def load_contract_summary() -> dict[str, dict[str, str]]:
    """Load contract summary keyed by subsector code."""
    rows = load_csv(OUTPUTS_DIR / "completed_subsector_contract_audit_summary.csv")
    return {row["subsector_code"]: row for row in rows}


def load_quality_dashboard() -> dict[str, dict[str, str]]:
    """Load quality dashboard keyed by subsector code."""
    rows = load_csv(OUTPUTS_DIR / "completed_subsectors_quality_dashboard.csv")
    return {row["subsector_code"]: row for row in rows}


def load_frontend_summary() -> dict[str, Any]:
    """Load frontend standard postprocess summary."""
    return load_json(FRONTEND_DIR / "frontend_standard_postprocess_summary.json")


def load_csv(path: Path) -> list[dict[str, str]]:
    """Load CSV rows."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    """Write CSV rows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows([{field: row.get(field, "") for field in fieldnames} for row in rows])


def write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")


def rate(numerator: int, denominator: int) -> float:
    """Return safe coverage rate."""
    return numerator / denominator if denominator else 0.0


def safe_int(value: Any) -> int:
    """Parse int safely."""
    try:
        return int(float(str(value or "0").replace(",", "")))
    except (TypeError, ValueError):
        return 0


def safe_float(value: Any) -> float:
    """Parse float safely."""
    try:
        return float(str(value or "0").replace(",", ""))
    except (TypeError, ValueError):
        return 0.0


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    return argparse.ArgumentParser(description=__doc__).parse_args()


def main() -> None:
    """CLI entry point."""
    parse_args()
    payload = audit_alignment()
    print("Completed-subsector granularity alignment audit written.")
    print(f"status: {payload['status']}")
    print(f"required_fail_count: {payload['required_fail_count']}")
    print(f"target_gap_count: {payload['target_gap_count']}")
    print(f"summary: {payload['summary_path']}")
    print(f"checks: {payload['checks_path']}")


if __name__ == "__main__":
    main()
