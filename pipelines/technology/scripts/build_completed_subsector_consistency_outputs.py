"""Build consistency dashboards, source traces, and smart review queues."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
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

SOURCE_TRACE_FIELDS = [
    "subsector_code",
    "subsector_label",
    "ticker",
    "company_name",
    "revenue_source_rank",
    "revenue_source_name",
    "parent_product_name",
    "cleaned_entity_name",
    "entity_name",
    "entity_granularity",
    "entity_cleaning_class",
    "entity_cleaning_decision",
    "entity_description",
    "entity_source_type",
    "source_trace_type",
    "confidence",
    "entity_cleaning_confidence",
    "evidence_path",
    "source_url",
    "evidence_snippet",
    "trace_completeness",
]

REVIEW_QUEUE_FIELDS = [
    "smart_review_queue_rank",
    "smart_review_priority",
    "pipeline_consistency_score",
    "subsector_code",
    "subsector_label",
    "ticker",
    "company_name",
    "rank",
    "smart_review_reasons",
    "manual_accuracy_review_status",
    "manual_accuracy_decision",
    "manual_effective_scope_status",
    "manual_corrected_subsector_code",
    "manual_corrected_subsector_label",
    "manual_corrected_fit_status",
    "manual_review_severity",
    "manual_accuracy_confidence",
    "manual_recommended_corrective_action",
    "third_pass_audit_verdict",
    "third_pass_change_type",
    "third_pass_final_decision",
    "third_pass_final_subsector_code",
    "third_pass_final_subsector_label",
    "third_pass_final_fit_status",
    "third_pass_audit_note",
    "third_pass_confidence",
    "third_pass_needs_followup",
    "effective_subsector_code",
    "effective_subsector_label",
    "effective_fit_status",
    "effective_scope_status",
    "quality_score",
    "subsector_fit_status",
    "revenue_granularity",
    "product_detail_level",
    "business_change_risk",
    "llm_reasoning_priority",
    "product_entity_count",
    "specific_product_entity_count",
    "model_or_sku_entity_count",
    "product_entity_description_trace_coverage_rate",
    "product_entity_comparable_valid_peer_entity_rate",
    "product_entity_source_trace_review_flags",
    "product_entity_comparable_review_flags",
    "llm_revenue_reasoning_result_status",
    "llm_revenue_reasoning_result_flags",
    "recommended_next_action",
]

DASHBOARD_FIELDS = [
    "subsector_code",
    "subsector_label",
    "company_count",
    "avg_quality_score",
    "avg_pipeline_consistency_score",
    "avg_product_entity_count",
    "avg_specific_product_entity_count",
    "avg_model_or_sku_entity_count",
    "avg_description_trace_coverage_rate",
    "avg_entity_peer_coverage_rate",
    "companies_with_product_entities_rate",
    "companies_with_specific_entities_rate",
    "companies_with_model_or_sku_rate",
    "smart_review_critical_count",
    "smart_review_high_count",
    "smart_review_medium_count",
    "smart_review_low_count",
    "manual_reviewed_company_count",
    "manual_validated_keep_count",
    "manual_correction_required_count",
    "manual_out_of_scope_count",
    "manual_reclassify_count",
    "manual_adjacent_reference_count",
    "llm_packet_ready_company_count",
    "llm_executed_company_count",
    "source_trace_rows",
    "source_trace_complete_rate",
    "top_smart_review_reasons",
]


def build_consistency_outputs() -> dict[str, Any]:
    """Build consistency artifacts for completed subsectors."""
    combined_dashboard = []
    combined_review = []
    combined_trace = []
    exports = []

    for config in SUBSECTORS:
        final_rows = load_csv(config["dir"] / "outputs" / config["final_csv_name"])
        entity_payload = load_json(config["dir"] / "outputs" / "product_entity_layer.json")
        trace_rows = build_source_trace_rows(entity_payload.get("records", []))
        review_rows = build_review_queue_rows(final_rows)
        dashboard_row = build_dashboard_row(config, final_rows, trace_rows)

        output_dir = config["dir"] / "outputs"
        write_csv(output_dir / "product_entity_source_trace.csv", trace_rows, SOURCE_TRACE_FIELDS)
        write_json(output_dir / "product_entity_source_trace.json", {"records": trace_rows, "record_count": len(trace_rows)})
        write_csv(output_dir / "smart_review_queue.csv", review_rows, REVIEW_QUEUE_FIELDS)
        write_json(output_dir / "smart_review_queue.json", {"records": review_rows, "record_count": len(review_rows)})
        write_csv(output_dir / "subsector_quality_dashboard.csv", [dashboard_row], DASHBOARD_FIELDS)
        write_json(output_dir / "subsector_quality_dashboard.json", dashboard_row)

        combined_dashboard.append(dashboard_row)
        combined_review.extend(review_rows)
        combined_trace.extend(trace_rows)
        exports.append(
            {
                "subsector_code": config["code"],
                "subsector_label": config["label"],
                "source_trace_rows": len(trace_rows),
                "smart_review_rows": len(review_rows),
            }
        )

    sector_outputs = SECTOR_DIR / "outputs"
    write_csv(sector_outputs / "completed_subsectors_product_entity_source_trace.csv", combined_trace, SOURCE_TRACE_FIELDS)
    write_json(sector_outputs / "completed_subsectors_product_entity_source_trace.json", {"records": combined_trace, "record_count": len(combined_trace)})
    write_csv(sector_outputs / "completed_subsectors_smart_review_queue.csv", combined_review, REVIEW_QUEUE_FIELDS)
    write_json(sector_outputs / "completed_subsectors_smart_review_queue.json", {"records": combined_review, "record_count": len(combined_review)})
    write_csv(sector_outputs / "completed_subsectors_quality_dashboard.csv", combined_dashboard, DASHBOARD_FIELDS)
    payload = {
        "output_id": "technology_hardware_completed_subsectors_consistency_outputs_v1",
        "status": "generated",
        "exports": exports,
        "dashboard": combined_dashboard,
    }
    write_json(sector_outputs / "completed_subsectors_quality_dashboard.json", payload)
    return payload


def build_source_trace_rows(records: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Build one source-trace row per kept product entity."""
    rows = []
    for record in records:
        if record.get("entity_cleaning_decision") not in {"keep", "keep_rename", "keep_as_family"}:
            continue
        trace_type = source_trace_type(record)
        row = {field: "" for field in SOURCE_TRACE_FIELDS}
        row.update(
            {
                "subsector_code": record.get("subsector_code", ""),
                "subsector_label": record.get("subsector_label", ""),
                "ticker": record.get("ticker", ""),
                "company_name": record.get("company_name", ""),
                "revenue_source_rank": record.get("revenue_source_rank", ""),
                "revenue_source_name": record.get("revenue_source_name", ""),
                "parent_product_name": record.get("parent_product_name", ""),
                "cleaned_entity_name": record.get("cleaned_entity_name", ""),
                "entity_name": record.get("entity_name", ""),
                "entity_granularity": record.get("entity_granularity", ""),
                "entity_cleaning_class": record.get("entity_cleaning_class", ""),
                "entity_cleaning_decision": record.get("entity_cleaning_decision", ""),
                "entity_description": record.get("entity_description", ""),
                "entity_source_type": record.get("entity_source_type", ""),
                "source_trace_type": trace_type,
                "confidence": record.get("confidence", ""),
                "entity_cleaning_confidence": record.get("entity_cleaning_confidence", ""),
                "evidence_path": record.get("evidence_path", ""),
                "source_url": record.get("source_url", ""),
                "evidence_snippet": record.get("evidence_snippet", ""),
                "trace_completeness": trace_completeness(record, trace_type),
            }
        )
        rows.append(row)
    return sorted(rows, key=lambda item: (item["subsector_code"], item["ticker"], item["revenue_source_rank"], item["cleaned_entity_name"]))


def build_review_queue_rows(final_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Build smart review queue rows from final CSV rows."""
    rows = [
        {field: row.get(field, "") for field in REVIEW_QUEUE_FIELDS}
        for row in final_rows
        if row.get("smart_review_priority") in {"critical", "high", "medium"}
    ]
    priority_rank = {"critical": 1, "high": 2, "medium": 3}
    rows.sort(
        key=lambda item: (
            priority_rank.get(item.get("smart_review_priority", ""), 9),
            safe_float(item.get("pipeline_consistency_score"), 100),
            safe_int(item.get("rank"), 999999),
            item.get("ticker", ""),
        )
    )
    for index, row in enumerate(rows, start=1):
        row["smart_review_queue_rank"] = str(index)
    return rows


def build_dashboard_row(config: dict[str, Any], final_rows: list[dict[str, str]], trace_rows: list[dict[str, str]]) -> dict[str, str]:
    """Build one dashboard row for a subsector."""
    count = len(final_rows)
    priority_counts = Counter(row.get("smart_review_priority", "") for row in final_rows)
    manual_status_counts = Counter(row.get("manual_accuracy_review_status", "") for row in final_rows if row.get("manual_accuracy_review_status"))
    manual_scope_counts = Counter(row.get("manual_effective_scope_status", "") for row in final_rows if row.get("manual_effective_scope_status"))
    reason_counts = Counter(
        reason
        for row in final_rows
        for reason in split_list(row.get("smart_review_reasons", ""))
        if reason != "no_immediate_review_needed"
    )
    complete_trace_count = sum(1 for row in trace_rows if row.get("trace_completeness") == "complete")
    return {
        "subsector_code": config["code"],
        "subsector_label": config["label"],
        "company_count": str(count),
        "avg_quality_score": f"{average(row.get('quality_score') for row in final_rows):.2f}",
        "avg_pipeline_consistency_score": f"{average(row.get('pipeline_consistency_score') for row in final_rows):.2f}",
        "avg_product_entity_count": f"{average(row.get('product_entity_count') for row in final_rows):.2f}",
        "avg_specific_product_entity_count": f"{average(row.get('specific_product_entity_count') for row in final_rows):.2f}",
        "avg_model_or_sku_entity_count": f"{average(row.get('model_or_sku_entity_count') for row in final_rows):.2f}",
        "avg_description_trace_coverage_rate": f"{average(row.get('product_entity_description_trace_coverage_rate') for row in final_rows):.4f}",
        "avg_entity_peer_coverage_rate": f"{average(row.get('product_entity_comparable_valid_peer_entity_rate') for row in final_rows):.4f}",
        "companies_with_product_entities_rate": f"{rate(sum(safe_int(row.get('product_entity_count')) > 0 for row in final_rows), count):.4f}",
        "companies_with_specific_entities_rate": f"{rate(sum(safe_int(row.get('specific_product_entity_count')) > 0 for row in final_rows), count):.4f}",
        "companies_with_model_or_sku_rate": f"{rate(sum(safe_int(row.get('model_or_sku_entity_count')) > 0 for row in final_rows), count):.4f}",
        "smart_review_critical_count": str(priority_counts.get("critical", 0)),
        "smart_review_high_count": str(priority_counts.get("high", 0)),
        "smart_review_medium_count": str(priority_counts.get("medium", 0)),
        "smart_review_low_count": str(priority_counts.get("low", 0)),
        "manual_reviewed_company_count": str(sum(bool(row.get("manual_accuracy_review_status")) for row in final_rows)),
        "manual_validated_keep_count": str(manual_status_counts.get("manual_validated_keep", 0)),
        "manual_correction_required_count": str(manual_status_counts.get("manual_correction_required", 0)),
        "manual_out_of_scope_count": str(manual_scope_counts.get("exclude_from_current_technology_hardware_lane", 0)),
        "manual_reclassify_count": str(
            manual_scope_counts.get("reclassify_to_technology_hardware_subsector", 0)
            + manual_scope_counts.get("reclassify_out_of_current_subsector", 0)
        ),
        "manual_adjacent_reference_count": str(manual_status_counts.get("manual_validated_adjacent_reference", 0)),
        "llm_packet_ready_company_count": str(sum(row.get("llm_revenue_reasoning_packet_count", "0") != "0" for row in final_rows)),
        "llm_executed_company_count": str(sum(row.get("llm_revenue_reasoning_result_status") == "executed" for row in final_rows)),
        "source_trace_rows": str(len(trace_rows)),
        "source_trace_complete_rate": f"{rate(complete_trace_count, len(trace_rows)):.4f}",
        "top_smart_review_reasons": " | ".join(f"{key}:{value}" for key, value in reason_counts.most_common(12)),
    }


def source_trace_type(record: dict[str, Any]) -> str:
    """Classify source trace type."""
    source_type = record.get("entity_source_type", "") or "unknown_source"
    if record.get("source_url"):
        return f"{source_type}:url"
    if record.get("evidence_path"):
        return f"{source_type}:local_evidence"
    return f"{source_type}:untraced"


def trace_completeness(record: dict[str, Any], trace_type: str) -> str:
    """Return trace completeness label."""
    if record.get("entity_description") and (record.get("evidence_path") or record.get("source_url")):
        return "complete"
    if record.get("entity_description"):
        return "description_without_trace"
    if "untraced" in trace_type:
        return "missing_description_and_trace"
    return "trace_without_description"


def split_list(value: str) -> list[str]:
    """Split pipeline delimiter values."""
    return [item.strip() for item in str(value or "").split("|") if item.strip()]


def average(values: Any) -> float:
    """Average numeric values."""
    numbers = [safe_float(value, None) for value in values]
    numbers = [value for value in numbers if value is not None]
    return sum(numbers) / len(numbers) if numbers else 0.0


def rate(numerator: int, denominator: int) -> float:
    """Return safe rate."""
    return numerator / denominator if denominator else 0.0


def safe_int(value: Any, default: int = 0) -> int:
    """Parse int safely."""
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def safe_float(value: Any, default: float | None = 0.0) -> float | None:
    """Parse float safely."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def load_csv(path: Path) -> list[dict[str, str]]:
    """Load CSV rows."""
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    """Write CSV rows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows([{field: row.get(field, "") for field in fieldnames} for row in rows])


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    return argparse.ArgumentParser(description=__doc__).parse_args()


def main() -> None:
    """CLI entry point."""
    parse_args()
    payload = build_consistency_outputs()
    print("Consistency outputs written.")
    for item in payload["exports"]:
        print(
            f"{item['subsector_code']} {item['subsector_label']}: "
            f"{item['source_trace_rows']} source-trace rows, {item['smart_review_rows']} smart-review rows"
        )


if __name__ == "__main__":
    main()
