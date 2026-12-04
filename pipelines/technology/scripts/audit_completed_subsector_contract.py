"""Audit completed Technology Hardware subsectors against a shared contract."""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import dataclass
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

SUBSECTORS = [
    {
        "code": "10102010",
        "label": "Semiconductors",
        "slug": "semiconductors",
        "dir": SECTOR_DIR / "subsectors" / "10102010_semiconductors",
        "final_csv_name": "semiconductors_final_all_data.csv",
    },
    {
        "code": "10102015",
        "label": "Electronic Components",
        "slug": "electronic_components",
        "dir": SECTOR_DIR / "subsectors" / "10102015_electronic_components",
        "final_csv_name": "electronic_components_final_all_data.csv",
    },
    {
        "code": "10102020",
        "label": "Production Technology Equipment",
        "slug": "production_technology_equipment",
        "dir": SECTOR_DIR / "subsectors" / "10102020_production_technology_equipment",
        "final_csv_name": "production_technology_equipment_final_all_data.csv",
    },
    {
        "code": "10102030",
        "label": "Computer Hardware",
        "slug": "computer_hardware",
        "dir": SECTOR_DIR / "subsectors" / "10102030_computer_hardware",
        "final_csv_name": "computer_hardware_final_all_data.csv",
    },
    {
        "code": "10102035",
        "label": "Electronic Office Equipment",
        "slug": "electronic_office_equipment",
        "dir": SECTOR_DIR / "subsectors" / "10102035_electronic_office_equipment",
        "final_csv_name": "electronic_office_equipment_final_all_data.csv",
    },
]


@dataclass(frozen=True)
class ColumnRequirement:
    """Required column and active-row value coverage contract."""

    column: str
    description: str
    layer: str
    require_active_value: bool = True


REQUIRED_FINAL_COLUMNS = [
    ColumnRequirement("subsector_code", "ICB subsector code.", "company_universe"),
    ColumnRequirement("subsector_label", "ICB subsector label.", "company_universe"),
    ColumnRequirement("ticker", "Company ticker.", "company_universe"),
    ColumnRequirement("company_name", "Company name.", "company_universe"),
    ColumnRequirement("effective_scope_status", "Manual-adjusted active/reference/reclass status.", "company_universe"),
    ColumnRequirement("effective_subsector_code", "Manual-adjusted effective subsector code.", "company_universe"),
    ColumnRequirement("source_backed_status", "Source-backed product status.", "official_source"),
    ColumnRequirement("annual_filing_form_type", "Annual filing form type when available.", "official_source", False),
    ColumnRequirement("annual_filing_date", "Annual filing date when available.", "official_source", False),
    ColumnRequirement("revenue_source_count", "Count of mapped revenue sources.", "revenue_top3"),
    ColumnRequirement("source_1_name", "Top revenue/source context name.", "revenue_top3"),
    ColumnRequirement("source_1_revenue", "Top revenue/source amount or disclosure note.", "revenue_top3", False),
    ColumnRequirement("source_1_products", "Products mapped to top source.", "revenue_product"),
    ColumnRequirement("source_1_product_descriptions", "Descriptions mapped to top-source products.", "revenue_product"),
    ColumnRequirement("revenue_disclosure_level", "Productized revenue disclosure level.", "revenue_disclosure"),
    ColumnRequirement("sku_revenue_disclosure_status", "SKU/product-line disclosure status.", "revenue_disclosure"),
    ColumnRequirement("revenue_disclosure_note", "Plain-English revenue disclosure note.", "revenue_disclosure"),
    ColumnRequirement("product_name", "Subsector-level product lane name.", "product_layer"),
    ColumnRequirement("product_description", "Subsector-level product lane description.", "product_layer"),
    ColumnRequirement("named_product_count", "Named product layer count.", "product_layer"),
    ColumnRequirement("named_products", "Named products and product families.", "product_layer"),
    ColumnRequirement("product_entity_count", "Product entity count.", "product_entity_layer"),
    ColumnRequirement("product_entities", "Product entities, platforms, product families, or SKUs.", "product_entity_layer"),
    ColumnRequirement("product_entity_descriptions", "Raw product entity descriptions.", "product_entity_layer"),
    ColumnRequirement("product_entity_one_sentence_descriptions", "Clean one-sentence product entity descriptions.", "product_entity_layer"),
    ColumnRequirement("product_entity_description_quality", "Product entity description quality status.", "product_entity_layer"),
    ColumnRequirement("product_entity_description_cleaning_flags", "Product entity description cleaning flags.", "product_entity_layer"),
    ColumnRequirement("product_entity_source_trace_summary", "Product entity source trace summary.", "source_trace"),
    ColumnRequirement("product_comparable_top_matches", "Product-level comparable top matches.", "comparable_layer"),
    ColumnRequirement("product_comparable_relationship_tier_summary", "Product comparable tier summary.", "comparable_layer"),
    ColumnRequirement("product_entity_comparable_top_matches", "Entity-level comparable top matches.", "comparable_layer"),
    ColumnRequirement("product_entity_comparable_relationship_tier_summary", "Entity comparable tier summary.", "comparable_layer"),
    ColumnRequirement("nlp_candidate_count", "NLP candidate count.", "nlp_layer", False),
    ColumnRequirement("nlp_top_candidates", "NLP top candidates.", "nlp_layer", False),
    ColumnRequirement("llm_revenue_reasoning_packet_count", "LLM revenue reasoning packet count.", "llm_layer", False),
    ColumnRequirement("llm_revenue_reasoning_result_status", "LLM revenue reasoning execution status.", "llm_layer", False),
    ColumnRequirement("manual_accuracy_review_status", "Manual accuracy review status.", "human_review_layer", False),
    ColumnRequirement("manual_revenue_override_status", "Manual revenue override status.", "human_review_layer", False),
    ColumnRequirement("quality_score", "Pipeline quality score.", "qa_readiness"),
    ColumnRequirement("qa_flags", "Pipeline QA flags.", "qa_readiness", False),
    ColumnRequirement("recommended_next_action", "Recommended next action.", "qa_readiness"),
]

REQUIRED_OUTPUTS = [
    ("final_all_data", "{subsector_dir}/outputs/{final_csv_name}"),
    ("active_product_display_universe", "{subsector_dir}/outputs/{slug}_active_product_display_universe.csv"),
    ("active_reference_universe", "{subsector_dir}/outputs/{slug}_active_reference_universe.csv"),
    ("audit_all_data", "{subsector_dir}/outputs/{slug}_audit_all_data.csv"),
    ("product_readiness_review", "{subsector_dir}/outputs/{slug}_product_readiness_review.csv"),
    ("smart_review_queue", "{subsector_dir}/outputs/smart_review_queue.csv"),
    ("source_trace", "{subsector_dir}/outputs/product_entity_source_trace.csv"),
    ("revenue_product_map", "{subsector_dir}/outputs/revenue_product_map.json"),
    ("product_entity_layer", "{subsector_dir}/outputs/product_entity_layer.json"),
    ("llm_revenue_reasoning_packets", "{subsector_dir}/outputs/llm_revenue_reasoning_packets.json"),
]

TARGETS = [
    {
        "check_id": "target:llm_revenue_reasoning_executed_coverage",
        "field": "llm_revenue_reasoning_result_status",
        "expected": "executed",
        "target_rate": 0.90,
        "description": "Active display companies should have executed LLM revenue reasoning for repeatable filing/product logic.",
        "layer": "llm_layer",
    },
    {
        "check_id": "target:source_url_trace_coverage",
        "field": "product_entity_source_url_count",
        "minimum_number": 1,
        "target_rate": 0.90,
        "description": "Active display companies should have at least one URL-backed product entity source trace.",
        "layer": "source_trace",
    },
    {
        "check_id": "target:specific_product_entity_coverage",
        "field": "specific_product_entity_count",
        "minimum_number": 1,
        "target_rate": 0.80,
        "description": "Most active display companies should have model/SKU or named-platform entities beyond broad product families.",
        "layer": "product_entity_layer",
    },
]

CHECK_FIELDS = [
    "subsector_code",
    "subsector_label",
    "layer",
    "severity",
    "check_id",
    "description",
    "status",
    "row_count",
    "missing_column_count",
    "missing_value_count",
    "coverage_rate",
    "target_rate",
    "details",
]

SUMMARY_FIELDS = [
    "subsector_code",
    "subsector_label",
    "contract_status",
    "final_row_count",
    "active_display_row_count",
    "required_pass_count",
    "required_fail_count",
    "target_pass_count",
    "target_gap_count",
    "advisory_count",
    "major_gap_summary",
    "output_path",
]


def audit_completed_subsector_contract() -> dict[str, Any]:
    """Audit all completed subsectors and write sector-level reports."""
    all_checks = []
    summaries = []
    for config in SUBSECTORS:
        final_rows = load_csv(config["dir"] / "outputs" / config["final_csv_name"])
        active_rows = load_csv(config["dir"] / "outputs" / f"{config['slug']}_active_product_display_universe.csv")
        checks = []
        checks.extend(audit_required_outputs(config))
        checks.extend(audit_required_columns(config["code"], config["label"], active_rows, REQUIRED_FINAL_COLUMNS))
        checks.extend(audit_targets(config["code"], config["label"], active_rows))
        checks.extend(audit_advisory_distribution(config["code"], config["label"], active_rows))

        output_path = config["dir"] / "outputs" / f"{config['slug']}_contract_audit_checks.csv"
        write_csv(output_path, checks, CHECK_FIELDS)
        all_checks.extend(checks)
        summaries.append(build_summary(config, final_rows, active_rows, checks, output_path))

    sector_outputs = SECTOR_DIR / "outputs"
    write_csv(sector_outputs / "completed_subsector_contract_audit_checks.csv", all_checks, CHECK_FIELDS)
    write_csv(sector_outputs / "completed_subsector_contract_audit_summary.csv", summaries, SUMMARY_FIELDS)
    payload = {
        "audit_id": "technology_hardware_completed_subsector_contract_audit_v1",
        "status": "generated",
        "contract_version": "completed_subsector_standard_contract_v1",
        "subsector_count": len(SUBSECTORS),
        "check_count": len(all_checks),
        "completion_gate": completion_gate_status({"summaries": summaries}),
        "summaries": summaries,
        "checks": all_checks,
    }
    write_json(sector_outputs / "completed_subsector_contract_audit.json", payload)
    return payload


def completion_gate_status(payload: dict[str, Any]) -> dict[str, str]:
    """Return completion-gate status from audit summaries."""
    summaries = payload.get("summaries", [])
    required_failures = [
        summary
        for summary in summaries
        if parse_int(summary.get("required_fail_count", "0")) > 0
    ]
    target_gaps = [
        summary
        for summary in summaries
        if parse_int(summary.get("target_gap_count", "0")) > 0
    ]
    required_failure_summary = " | ".join(
        f"{summary.get('subsector_code', '')}:{summary.get('major_gap_summary', '')}"
        for summary in required_failures
    )
    target_gap_summary = " | ".join(
        f"{summary.get('subsector_code', '')}:{summary.get('major_gap_summary', '')}"
        for summary in target_gaps
    )
    return {
        "required_gate_status": "fail" if required_failures else "pass",
        "required_failure_count": str(sum(parse_int(summary.get("required_fail_count", "0")) for summary in summaries)),
        "target_gap_count": str(sum(parse_int(summary.get("target_gap_count", "0")) for summary in summaries)),
        "required_failure_summary": required_failure_summary,
        "target_gap_summary": target_gap_summary,
        "completion_rule": "required_fail_count must be 0; target gaps are recorded but do not block baseline completion.",
    }


def audit_required_outputs(config: dict[str, Any]) -> list[dict[str, str]]:
    """Audit required per-subsector output files."""
    checks = []
    for output_name, template in REQUIRED_OUTPUTS:
        path = Path(
            template.format(
                subsector_dir=config["dir"],
                slug=config["slug"],
                final_csv_name=config["final_csv_name"],
            )
        )
        exists = path.exists()
        checks.append(
            check_record(
                config["code"],
                config["label"],
                "pipeline_outputs",
                "required",
                f"required_output:{output_name}",
                f"Required pipeline output exists: {output_name}.",
                "pass" if exists else "fail",
                details=str(path.relative_to(BASE_DIR)) if exists else f"missing:{path}",
                missing_column_count=0 if exists else 1,
            )
        )
    return checks


def audit_required_columns(
    subsector_code: str,
    subsector_label: str,
    rows: list[dict[str, str]],
    requirements: list[ColumnRequirement],
) -> list[dict[str, str]]:
    """Audit required columns and active-row value coverage."""
    checks = []
    fieldnames = set(rows[0].keys()) if rows else set()
    row_count = len(rows)
    for requirement in requirements:
        column_exists = requirement.column in fieldnames
        checks.append(
            check_record(
                subsector_code,
                subsector_label,
                requirement.layer,
                "required",
                f"required_column:{requirement.column}",
                requirement.description,
                "pass" if column_exists else "fail",
                row_count=row_count,
                missing_column_count=0 if column_exists else 1,
                details="" if column_exists else f"Missing required column {requirement.column}.",
            )
        )
        if not requirement.require_active_value:
            continue
        if not column_exists:
            continue
        missing_value_count = sum(1 for row in rows if not non_empty(row.get(requirement.column, "")))
        coverage_rate = (row_count - missing_value_count) / row_count if row_count else 0
        checks.append(
            check_record(
                subsector_code,
                subsector_label,
                requirement.layer,
                "required",
                f"required_value:{requirement.column}",
                f"Active display rows must have values for {requirement.column}.",
                "pass" if missing_value_count == 0 and row_count > 0 else "fail",
                row_count=row_count,
                missing_value_count=missing_value_count,
                coverage_rate=coverage_rate,
                target_rate=1.0,
                details=f"{missing_value_count} active rows missing {requirement.column}.",
            )
        )
    return checks


def audit_targets(subsector_code: str, subsector_label: str, rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Audit productization target coverage levels."""
    checks = []
    for target in TARGETS:
        if "expected" in target:
            check = audit_target_coverage(
                subsector_code,
                subsector_label,
                rows,
                target["field"],
                target["expected"],
                target["target_rate"],
                target["description"],
                target["layer"],
                check_id=target["check_id"],
            )
        else:
            check = audit_numeric_minimum_coverage(
                subsector_code,
                subsector_label,
                rows,
                target["field"],
                target["minimum_number"],
                target["target_rate"],
                target["description"],
                target["layer"],
                check_id=target["check_id"],
            )
        checks.append(check)
    return checks


def audit_target_coverage(
    subsector_code: str,
    subsector_label: str,
    rows: list[dict[str, str]],
    field: str,
    expected: str,
    target_rate: float,
    description: str,
    layer: str,
    *,
    check_id: str | None = None,
) -> dict[str, str]:
    """Audit target coverage for rows where field equals expected."""
    row_count = len(rows)
    matched = sum(1 for row in rows if str(row.get(field, "")).strip() == expected)
    coverage_rate = matched / row_count if row_count else 0
    return check_record(
        subsector_code,
        subsector_label,
        layer,
        "target",
        check_id or f"target:{field}:{expected}",
        description,
        "pass" if coverage_rate >= target_rate else "gap",
        row_count=row_count,
        missing_value_count=row_count - matched,
        coverage_rate=coverage_rate,
        target_rate=target_rate,
        details=f"{matched}/{row_count} rows matched {field}={expected}.",
    )


def audit_numeric_minimum_coverage(
    subsector_code: str,
    subsector_label: str,
    rows: list[dict[str, str]],
    field: str,
    minimum_number: int,
    target_rate: float,
    description: str,
    layer: str,
    *,
    check_id: str,
) -> dict[str, str]:
    """Audit target coverage for numeric field >= minimum."""
    row_count = len(rows)
    matched = sum(1 for row in rows if parse_int(row.get(field, "")) >= minimum_number)
    coverage_rate = matched / row_count if row_count else 0
    return check_record(
        subsector_code,
        subsector_label,
        layer,
        "target",
        check_id,
        description,
        "pass" if coverage_rate >= target_rate else "gap",
        row_count=row_count,
        missing_value_count=row_count - matched,
        coverage_rate=coverage_rate,
        target_rate=target_rate,
        details=f"{matched}/{row_count} rows have {field}>={minimum_number}.",
    )


def audit_advisory_distribution(
    subsector_code: str,
    subsector_label: str,
    rows: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Add non-blocking distribution checks for analyst visibility."""
    checks = []
    for field in [
        "revenue_disclosure_level",
        "sku_revenue_disclosure_status",
        "product_entity_description_quality",
        "product_detail_level",
        "subsector_fit_status",
    ]:
        checks.append(
            check_record(
                subsector_code,
                subsector_label,
                "distribution",
                "advisory",
                f"distribution:{field}",
                f"Distribution of {field}.",
                "info",
                row_count=len(rows),
                details=format_distribution(rows, field),
            )
        )
    return checks


def build_summary(
    config: dict[str, Any],
    final_rows: list[dict[str, str]],
    active_rows: list[dict[str, str]],
    checks: list[dict[str, str]],
    output_path: Path,
) -> dict[str, str]:
    """Build one subsector audit summary row."""
    required_failures = [check for check in checks if check["severity"] == "required" and check["status"] == "fail"]
    target_gaps = [check for check in checks if check["severity"] == "target" and check["status"] == "gap"]
    required_pass_count = sum(1 for check in checks if check["severity"] == "required" and check["status"] == "pass")
    target_pass_count = sum(1 for check in checks if check["severity"] == "target" and check["status"] == "pass")
    advisory_count = sum(1 for check in checks if check["severity"] == "advisory")
    if required_failures:
        status = "fail_required_contract"
    elif target_gaps:
        status = "pass_required_with_target_gaps"
    else:
        status = "pass_required_and_targets"
    major_gaps = " | ".join(
        [check["check_id"] for check in required_failures[:6]]
        + [check["check_id"] for check in target_gaps[:6]]
    )
    return {
        "subsector_code": config["code"],
        "subsector_label": config["label"],
        "contract_status": status,
        "final_row_count": str(len(final_rows)),
        "active_display_row_count": str(len(active_rows)),
        "required_pass_count": str(required_pass_count),
        "required_fail_count": str(len(required_failures)),
        "target_pass_count": str(target_pass_count),
        "target_gap_count": str(len(target_gaps)),
        "advisory_count": str(advisory_count),
        "major_gap_summary": major_gaps,
        "output_path": str(output_path.relative_to(BASE_DIR)),
    }


def check_record(
    subsector_code: str,
    subsector_label: str,
    layer: str,
    severity: str,
    check_id: str,
    description: str,
    status: str,
    *,
    row_count: int = 0,
    missing_column_count: int = 0,
    missing_value_count: int = 0,
    coverage_rate: float | None = None,
    target_rate: float | None = None,
    details: str = "",
) -> dict[str, str]:
    """Build a normalized audit check row."""
    return {
        "subsector_code": subsector_code,
        "subsector_label": subsector_label,
        "layer": layer,
        "severity": severity,
        "check_id": check_id,
        "description": description,
        "status": status,
        "row_count": str(row_count),
        "missing_column_count": str(missing_column_count),
        "missing_value_count": str(missing_value_count),
        "coverage_rate": "" if coverage_rate is None else f"{coverage_rate:.4f}",
        "target_rate": "" if target_rate is None else f"{target_rate:.4f}",
        "details": details,
    }


def non_empty(value: Any) -> bool:
    """Return whether a value should count as present in final output."""
    return str(value or "").strip() != ""


def parse_int(value: Any) -> int:
    """Parse an integer-like field safely."""
    try:
        return int(float(str(value or "0").strip()))
    except ValueError:
        return 0


def format_distribution(rows: list[dict[str, str]], field: str) -> str:
    """Format a compact value distribution for one field."""
    counts: dict[str, int] = {}
    for row in rows:
        value = str(row.get(field, "") or "blank")
        counts[value] = counts.get(value, 0) + 1
    return " | ".join(f"{key}:{value}" for key, value in sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def load_csv(path: Path) -> list[dict[str, str]]:
    """Load CSV rows, returning empty rows when an output is not present."""
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    """Write CSV rows with stable columns."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fieldnames})


def write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write JSON with stable formatting."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--enforce-required",
        action="store_true",
        help="Exit nonzero when any completed subsector has required_fail_count > 0.",
    )
    args = parser.parse_args()
    payload = audit_completed_subsector_contract()
    gate = payload["completion_gate"]
    print("Completed-subsector contract audit written.")
    for summary in payload["summaries"]:
        print(
            f"{summary['subsector_code']} {summary['subsector_label']}: "
            f"{summary['contract_status']} "
            f"required_fail={summary['required_fail_count']} "
            f"target_gap={summary['target_gap_count']}"
        )
    print(
        "Completion gate:",
        f"required={gate['required_gate_status']}",
        f"required_failures={gate['required_failure_count']}",
        f"target_gaps_recorded={gate['target_gap_count']}",
    )
    print(
        "Output:",
        (SECTOR_DIR / "outputs" / "completed_subsector_contract_audit_summary.csv").relative_to(BASE_DIR),
    )
    if args.enforce_required and gate["required_gate_status"] != "pass":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
