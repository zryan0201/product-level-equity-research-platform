"""Import the Consumer Digital Services manual scope review into pipeline registries."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import import_software_scope_review as shared_import
from build_consumer_digital_services_subsector_pipeline import (
    CONSUMER_DIGITAL_SERVICES_DIR,
    LANE_DEFINITIONS,
    MANUAL_CONSUMER_DIGITAL_LANE_OVERRIDE_PATH,
    SOFTWARE_SERVICES_SECTOR_DIR,
)
from icb_technology_taxonomy import BASE_DIR
from import_completed_subsector_manual_accuracy_review import CSV_FIELDS as MANUAL_ACCURACY_FIELDS
from import_completed_subsectors_manual_filled_review import REVENUE_OVERRIDE_FIELDS

SUBSECTOR_CODE = "10101020"
SUBSECTOR_LABEL = "Consumer Digital Services"
DEFAULT_SOURCE_FILE = Path.home() / "Downloads" / "consumer_digital_services_scope_manual_review_queue_20260525_reviewed_v2.csv"

MANUAL_ACCURACY_JSON = CONSUMER_DIGITAL_SERVICES_DIR / "outputs" / "manual_accuracy_review_registry.json"
MANUAL_ACCURACY_CSV = CONSUMER_DIGITAL_SERVICES_DIR / "outputs" / "manual_accuracy_review_registry.csv"
MANUAL_REVENUE_TOP3_JSON = CONSUMER_DIGITAL_SERVICES_DIR / "outputs" / "manual_revenue_top3_overrides.json"
MANUAL_REVENUE_TOP3_CSV = CONSUMER_DIGITAL_SERVICES_DIR / "outputs" / "manual_revenue_top3_overrides.csv"
MANUAL_PRODUCT_REVIEW_JSON = CONSUMER_DIGITAL_SERVICES_DIR / "outputs" / "manual_product_review_overrides.json"
MANUAL_PRODUCT_REVIEW_CSV = CONSUMER_DIGITAL_SERVICES_DIR / "outputs" / "manual_product_review_overrides.csv"
REVENUE_PRODUCT_OVERRIDE_JSON = CONSUMER_DIGITAL_SERVICES_DIR / "review" / "revenue_product_manual_overrides.json"
REVENUE_PRODUCT_OVERRIDE_CSV = CONSUMER_DIGITAL_SERVICES_DIR / "review" / "revenue_product_manual_overrides.csv"
FOURTH_AUDIT_JSON = CONSUMER_DIGITAL_SERVICES_DIR / "outputs" / "manual_fourth_audit_reasoning_overrides.json"
FOURTH_AUDIT_CSV = CONSUMER_DIGITAL_SERVICES_DIR / "outputs" / "manual_fourth_audit_reasoning_overrides.csv"
IMPORT_SUMMARY_JSON = CONSUMER_DIGITAL_SERVICES_DIR / "review" / "consumer_digital_services_scope_manual_review_import_summary.json"
POST_IMPORT_UNRESOLVED_CSV = CONSUMER_DIGITAL_SERVICES_DIR / "review" / "consumer_digital_services_scope_post_manual_unresolved_queue.csv"
RULE_LEARNING_DIR = CONSUMER_DIGITAL_SERVICES_DIR / "review" / "machine_rule_learning"
RULE_LEARNING_SUMMARY_JSON = RULE_LEARNING_DIR / "consumer_digital_services_rule_learning_summary_20260525.json"
RULEBOOK_JSON = RULE_LEARNING_DIR / "consumer_digital_services_rulebook_seed_20260525.json"

SECTOR_MANUAL_ACCURACY_JSON = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "consumer_digital_services_manual_accuracy_review_registry.json"
SECTOR_MANUAL_ACCURACY_CSV = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "consumer_digital_services_manual_accuracy_review_registry.csv"
SECTOR_MANUAL_REVENUE_TOP3_JSON = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "consumer_digital_services_manual_revenue_top3_overrides.json"
SECTOR_MANUAL_REVENUE_TOP3_CSV = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "consumer_digital_services_manual_revenue_top3_overrides.csv"
SECTOR_MANUAL_PRODUCT_REVIEW_JSON = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "consumer_digital_services_manual_product_review_overrides.json"
SECTOR_MANUAL_PRODUCT_REVIEW_CSV = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "consumer_digital_services_manual_product_review_overrides.csv"

LANE_OVERRIDE_CSV = CONSUMER_DIGITAL_SERVICES_DIR / "outputs" / "manual_consumer_digital_lane_overrides.csv"

REVENUE_PRODUCT_OVERRIDE_FIELDS = shared_import.REVENUE_PRODUCT_OVERRIDE_FIELDS
MANUAL_PRODUCT_REVIEW_FIELDS = shared_import.MANUAL_PRODUCT_REVIEW_FIELDS
LANE_OVERRIDE_FIELDS = shared_import.LANE_OVERRIDE_FIELDS
FOURTH_AUDIT_FIELDS = [
    "ticker",
    "company_name",
    "issue_type",
    "review_decision",
    "keep_in_software_scope",
    "corrected_icb_bucket",
    "corrected_software_lane",
    "revenue_source_quality",
    "review_confidence",
    "needs_numeric_followup_bool",
    "core_software_peer_eligible",
    "broad_software_computer_services_scope",
    "audit_risk_tier",
    "audit_issue_flags",
    "pipeline_fix",
    "public_source_url",
    "expanded_recommendation",
    "fourth_audit_change_note",
    "reviewer_evidence_note",
    "reviewed_at",
    "source_file",
]


def import_consumer_digital_services_scope_review(source_file: Path = DEFAULT_SOURCE_FILE) -> dict[str, Any]:
    """Import analyst-reviewed Consumer Digital Services scope and revenue corrections."""
    configure_shared_import()
    summary = shared_import.import_software_scope_review(source_file=source_file, high_priority_file=None)
    source_file = source_file.expanduser().resolve()
    rows = shared_import.load_csv(source_file)
    fourth_records = [fourth_audit_record(row, source_file) for row in rows if shared_import.clean_ticker(row.get("ticker"))]
    write_fourth_audit_records(fourth_records, source_file)
    summary["import_id"] = "consumer_digital_services_scope_manual_review_import_v1"
    summary["manual_fourth_audit_reasoning_record_count"] = len(fourth_records)
    summary["manual_fourth_audit_risk_tier_counts"] = dict(Counter(record["audit_risk_tier"] for record in fourth_records))
    summary["outputs"]["manual_fourth_audit_reasoning_overrides"] = str(FOURTH_AUDIT_JSON.relative_to(BASE_DIR))
    write_json(IMPORT_SUMMARY_JSON, summary)
    return summary


def configure_shared_import() -> None:
    """Point the shared Software import machinery at Consumer Digital Services."""
    shared_import.SUBSECTOR_CODE = SUBSECTOR_CODE
    shared_import.SUBSECTOR_LABEL = SUBSECTOR_LABEL
    shared_import.CONSUMER_DIGITAL_CODE = SUBSECTOR_CODE
    shared_import.CONSUMER_DIGITAL_LABEL = SUBSECTOR_LABEL
    shared_import.SOFTWARE_DIR = CONSUMER_DIGITAL_SERVICES_DIR
    shared_import.SOFTWARE_SERVICES_SECTOR_DIR = SOFTWARE_SERVICES_SECTOR_DIR
    shared_import.LANE_DEFINITIONS = LANE_DEFINITIONS
    shared_import.MANUAL_SOFTWARE_LANE_OVERRIDE_PATH = MANUAL_CONSUMER_DIGITAL_LANE_OVERRIDE_PATH

    shared_import.MANUAL_ACCURACY_JSON = MANUAL_ACCURACY_JSON
    shared_import.MANUAL_ACCURACY_CSV = MANUAL_ACCURACY_CSV
    shared_import.MANUAL_REVENUE_TOP3_JSON = MANUAL_REVENUE_TOP3_JSON
    shared_import.MANUAL_REVENUE_TOP3_CSV = MANUAL_REVENUE_TOP3_CSV
    shared_import.MANUAL_PRODUCT_REVIEW_JSON = MANUAL_PRODUCT_REVIEW_JSON
    shared_import.MANUAL_PRODUCT_REVIEW_CSV = MANUAL_PRODUCT_REVIEW_CSV
    shared_import.REVENUE_PRODUCT_OVERRIDE_JSON = REVENUE_PRODUCT_OVERRIDE_JSON
    shared_import.REVENUE_PRODUCT_OVERRIDE_CSV = REVENUE_PRODUCT_OVERRIDE_CSV
    shared_import.IMPORT_SUMMARY_JSON = IMPORT_SUMMARY_JSON
    shared_import.POST_IMPORT_UNRESOLVED_CSV = POST_IMPORT_UNRESOLVED_CSV
    shared_import.RULE_LEARNING_DIR = RULE_LEARNING_DIR
    shared_import.RULE_LEARNING_SUMMARY_JSON = RULE_LEARNING_SUMMARY_JSON
    shared_import.RULEBOOK_JSON = RULEBOOK_JSON

    shared_import.SECTOR_MANUAL_ACCURACY_JSON = SECTOR_MANUAL_ACCURACY_JSON
    shared_import.SECTOR_MANUAL_ACCURACY_CSV = SECTOR_MANUAL_ACCURACY_CSV
    shared_import.SECTOR_MANUAL_REVENUE_TOP3_JSON = SECTOR_MANUAL_REVENUE_TOP3_JSON
    shared_import.SECTOR_MANUAL_REVENUE_TOP3_CSV = SECTOR_MANUAL_REVENUE_TOP3_CSV
    shared_import.SECTOR_MANUAL_PRODUCT_REVIEW_JSON = SECTOR_MANUAL_PRODUCT_REVIEW_JSON
    shared_import.SECTOR_MANUAL_PRODUCT_REVIEW_CSV = SECTOR_MANUAL_PRODUCT_REVIEW_CSV

    shared_import.manual_policy = manual_policy
    shared_import.write_manual_accuracy = write_manual_accuracy
    shared_import.write_revenue_product_overrides = write_revenue_product_overrides
    shared_import.write_manual_revenue_top3 = write_manual_revenue_top3
    shared_import.write_manual_product_reviews = write_manual_product_reviews
    shared_import.write_lane_overrides = write_lane_overrides
    shared_import.write_rule_learning_assets = write_rule_learning_assets
    shared_import.product_description = product_description
    shared_import.revenue_numeric_use = revenue_numeric_use


def manual_policy(row: dict[str, str]) -> dict[str, str]:
    """Map reviewer decisions to the shared completed-subsector policy fields."""
    decision = shared_import.clean_code(row.get("reviewer_final_decision"))
    fit = shared_import.clean_code(row.get("reviewer_corrected_fit_status"))
    active = shared_import.clean_bool(row.get("reviewer_keep_in_active_display"))

    if active:
        return {
            "decision": "keep_current",
            "scope": "current_subsector_validated",
            "review_status": "manual_validated_keep",
            "severity": "ok" if fit == "core_in_scope" else "minor",
            "corrected_code": SUBSECTOR_CODE,
            "corrected_label": SUBSECTOR_LABEL,
        }

    if decision in {"scope_boundary_keep_adjacent", "scope_boundary_keep_partial", "scope_boundary_keep_partial_but_inactive"} or fit == "partial_or_adjacent_in_scope":
        return {
            "decision": "downgrade_to_adjacent_product_fit",
            "scope": "current_subsector_adjacent_reference",
            "review_status": "manual_validated_adjacent_reference",
            "severity": "minor",
            "corrected_code": SUBSECTOR_CODE,
            "corrected_label": SUBSECTOR_LABEL,
        }

    return {
        "decision": "reclassify_out_of_current_subsector",
        "scope": "reclassify_out_of_current_subsector",
        "review_status": "manual_correction_required",
        "severity": "major",
        "corrected_code": "OUT_OF_SCOPE",
        "corrected_label": "Out of Core Consumer Digital Services Scope",
    }


def revenue_numeric_use(row: dict[str, str]) -> str:
    """Return a compact numeric-use label from revenue status and scope decision."""
    active = shared_import.clean_bool(row.get("reviewer_keep_in_active_display"))
    status = shared_import.clean_code(row.get("reviewer_revenue_source_status"))
    if not active or "not_consumer_digital" in status:
        return "do_not_use_as_core_consumer_digital_product_revenue"
    if "no_product_split" in status or "minimal_revenue" in status or "metric_only" in status:
        return "use_as_segment_or_single_source_only"
    if "non_gaap_metric" in status or "non_scope_mix" in status:
        return "use_with_scope_caveat"
    return "use_as_reviewed"


def fourth_audit_record(row: dict[str, str], source_file: Path) -> dict[str, str]:
    """Build a manual reasoning backfill row from the reviewed scope/revenue audit."""
    active = shared_import.clean_bool(row.get("reviewer_keep_in_active_display"))
    fit = shared_import.clean_code(row.get("reviewer_corrected_fit_status"))
    revenue_status = shared_import.clean_code(row.get("reviewer_revenue_source_status"))
    confidence = shared_import.clean(row.get("reviewer_confidence"))
    risk_tier = "low"
    if not active or fit == "out_of_scope":
        risk_tier = "high"
    elif confidence == "medium" or "no_product_split" in revenue_status or "metric_only" in revenue_status or "minimal_revenue" in revenue_status:
        risk_tier = "medium"
    needs_numeric_followup = any(
        token in revenue_status
        for token in ["no_product_split", "metric_only", "minimal_revenue", "non_scope_mix"]
    )
    issue_flags = shared_import.compact_join(
        [
            row.get("risk_flags"),
            row.get("second_review_issue_type"),
            f"reviewer_decision={shared_import.clean(row.get('reviewer_final_decision'))}",
            f"active_display={shared_import.clean(row.get('reviewer_keep_in_active_display'))}",
        ]
    )
    return {
        "ticker": shared_import.clean_ticker(row.get("ticker")),
        "company_name": shared_import.clean(row.get("company_name")),
        "issue_type": shared_import.clean(row.get("second_review_issue_type") or row.get("review_bucket")),
        "review_decision": shared_import.clean(row.get("reviewer_final_decision")),
        "keep_in_software_scope": "TRUE" if active else "FALSE",
        "corrected_icb_bucket": SUBSECTOR_LABEL if active or fit == "partial_or_adjacent_in_scope" else "Out of Core Consumer Digital Services Scope",
        "corrected_software_lane": shared_import.clean(row.get("reviewer_business_lane")),
        "revenue_source_quality": shared_import.clean(row.get("reviewer_revenue_source_status")),
        "review_confidence": confidence,
        "needs_numeric_followup_bool": "TRUE" if needs_numeric_followup else "FALSE",
        "core_software_peer_eligible": "TRUE" if active and fit == "core_in_scope" else "FALSE",
        "broad_software_computer_services_scope": "TRUE" if active or fit == "partial_or_adjacent_in_scope" else "FALSE",
        "audit_risk_tier": risk_tier,
        "audit_issue_flags": issue_flags,
        "pipeline_fix": shared_import.clean(row.get("reviewer_final_decision")),
        "public_source_url": shared_import.clean(row.get("reviewer_source_url")),
        "expanded_recommendation": shared_import.clean(row.get("reviewer_notes")),
        "fourth_audit_change_note": shared_import.clean(row.get("second_review_change_summary")),
        "reviewer_evidence_note": shared_import.compact_join([row.get("reviewer_notes"), row.get("source_1_product_descriptions")]),
        "reviewed_at": shared_import.clean(row.get("reviewer_completed_at")) or date.today().isoformat(),
        "source_file": str(source_file),
    }


def product_description(row: dict[str, str], product: str, source_name: str, source_index: int) -> str:
    """Return a compact Consumer Digital Services product/source description."""
    explicit = shared_import.split_values(row.get(f"source_{source_index}_product_descriptions"))
    explicit.extend(shared_import.split_values(row.get("product_entity_descriptions")))
    for description in explicit:
        if product.lower() in description.lower() or len(explicit) == 1:
            return shared_import.trim_sentence(description, 300)
    lane = shared_import.clean(row.get("reviewer_business_lane"))
    return shared_import.trim_sentence(
        f"{product} is tied to {source_name or 'the reviewed consumer digital revenue source'} for {shared_import.clean(row.get('company_name'))}. Manual lane: {lane}.",
        300,
    )


def write_manual_accuracy(records: list[dict[str, str]], source_file: Path) -> None:
    """Write local Consumer Digital Services manual accuracy registry."""
    payload = {
        "registry_id": "consumer_digital_services_manual_accuracy_review_registry_v1",
        "status": "generated_from_deep_manual_review",
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "record_count": len(records),
        "decision_counts": dict(Counter(record["manual_accuracy_decision"] for record in records)),
        "review_status_counts": dict(Counter(record["manual_accuracy_review_status"] for record in records)),
        "effective_scope_counts": dict(Counter(record["manual_effective_scope_status"] for record in records)),
        "records": records,
    }
    write_json(MANUAL_ACCURACY_JSON, payload)
    write_json(SECTOR_MANUAL_ACCURACY_JSON, payload)
    write_csv(MANUAL_ACCURACY_CSV, records, MANUAL_ACCURACY_FIELDS)
    write_csv(SECTOR_MANUAL_ACCURACY_CSV, records, MANUAL_ACCURACY_FIELDS)


def write_revenue_product_overrides(records: list[dict[str, Any]], source_file: Path) -> None:
    """Write detailed revenue/product overrides."""
    payload = {
        "override_id": "consumer_digital_services_revenue_product_manual_overrides_v1",
        "status": "generated_from_deep_manual_review",
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "record_count": len(records),
        "decision_counts": dict(Counter(record["manual_decision"] for record in records)),
        "records": records,
    }
    write_json(REVENUE_PRODUCT_OVERRIDE_JSON, payload)
    csv_rows = [{**record, "top_revenue_sources_json": json.dumps(record["top_revenue_sources"], ensure_ascii=False)} for record in records]
    write_csv(REVENUE_PRODUCT_OVERRIDE_CSV, csv_rows, REVENUE_PRODUCT_OVERRIDE_FIELDS)


def write_manual_revenue_top3(records: list[dict[str, str]], source_file: Path) -> None:
    """Write final CSV top-3 revenue overrides."""
    payload = {
        "override_id": "consumer_digital_services_manual_revenue_top3_overrides_v1",
        "status": "generated_from_deep_manual_review",
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "record_count": len(records),
        "granularity_counts": dict(Counter(record["manual_revenue_granularity"] for record in records)),
        "records": records,
    }
    write_json(MANUAL_REVENUE_TOP3_JSON, payload)
    write_json(SECTOR_MANUAL_REVENUE_TOP3_JSON, payload)
    write_csv(MANUAL_REVENUE_TOP3_CSV, records, REVENUE_OVERRIDE_FIELDS)
    write_csv(SECTOR_MANUAL_REVENUE_TOP3_CSV, records, REVENUE_OVERRIDE_FIELDS)


def write_manual_product_reviews(records: list[dict[str, str]], source_file: Path) -> None:
    """Write manual product/entity additions."""
    payload = {
        "override_id": "consumer_digital_services_manual_product_review_overrides_v1",
        "status": "generated_from_deep_manual_review",
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "record_count": len(records),
        "records": records,
    }
    write_json(MANUAL_PRODUCT_REVIEW_JSON, payload)
    write_json(SECTOR_MANUAL_PRODUCT_REVIEW_JSON, payload)
    write_csv(MANUAL_PRODUCT_REVIEW_CSV, records, shared_import.MANUAL_PRODUCT_REVIEW_FIELDS)
    write_csv(SECTOR_MANUAL_PRODUCT_REVIEW_CSV, records, shared_import.MANUAL_PRODUCT_REVIEW_FIELDS)


def write_lane_overrides(records: list[dict[str, str]], source_file: Path) -> None:
    """Write machine-learnable manual lane overrides."""
    payload = {
        "override_id": "consumer_digital_services_manual_lane_overrides_v1",
        "status": "generated_from_deep_manual_review",
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "record_count": len(records),
        "lane_counts": dict(Counter(record["manual_product_lane"] for record in records)),
        "records": records,
    }
    write_json(MANUAL_CONSUMER_DIGITAL_LANE_OVERRIDE_PATH, payload)
    write_csv(LANE_OVERRIDE_CSV, records, LANE_OVERRIDE_FIELDS)


def write_fourth_audit_records(records: list[dict[str, str]], source_file: Path) -> None:
    """Write manual reasoning backfill layer for final CSV coverage accounting."""
    payload = {
        "override_id": "consumer_digital_services_manual_reasoning_overrides_v1",
        "status": "generated_from_deep_manual_review",
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "record_count": len(records),
        "decision_counts": dict(Counter(record["review_decision"] for record in records)),
        "risk_tier_counts": dict(Counter(record["audit_risk_tier"] for record in records)),
        "records": records,
    }
    write_json(FOURTH_AUDIT_JSON, payload)
    write_csv(FOURTH_AUDIT_CSV, records, FOURTH_AUDIT_FIELDS)


def write_rule_learning_assets(
    records: list[dict[str, str]],
    lane_records: list[dict[str, str]],
    source_rows: list[dict[str, str]],
    source_file: Path,
) -> None:
    """Write a compact rulebook seed from manual review decisions."""
    RULE_LEARNING_DIR.mkdir(parents=True, exist_ok=True)
    excluded = [
        {
            "ticker": record["ticker"],
            "company_name": record["company_name"],
            "fit_status": record["corrected_fit_status"],
            "reason": record["third_pass_audit_note"],
        }
        for record in records
        if record["manual_effective_scope_status"] == "reclassify_out_of_current_subsector"
    ]
    adjacent = [
        {
            "ticker": record["ticker"],
            "company_name": record["company_name"],
            "fit_status": record["corrected_fit_status"],
            "reason": record["third_pass_audit_note"],
        }
        for record in records
        if record["manual_effective_scope_status"] == "current_subsector_adjacent_reference"
    ]
    rulebook = {
        "rulebook_id": "consumer_digital_services_manual_rulebook_seed_20260525",
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "manual_lane_override_count": len(lane_records),
        "manual_lane_overrides": lane_records,
        "exclude_from_active_consumer_digital_rules": excluded,
        "adjacent_reference_rules": adjacent,
    }
    summary = {
        "summary_id": "consumer_digital_services_rule_learning_summary_20260525",
        "source_file": str(source_file),
        "lane_override_count": len(lane_records),
        "lane_counts": dict(Counter(record["manual_product_lane"] for record in lane_records)),
        "exclude_from_active_count": len(excluded),
        "adjacent_reference_count": len(adjacent),
        "completion_status_counts": dict(Counter(shared_import.clean(row.get("reviewer_completion_status")) for row in source_rows)),
    }
    write_json(RULEBOOK_JSON, rulebook)
    write_json(RULE_LEARNING_SUMMARY_JSON, summary)


def write_csv(path: Path, rows: list[dict[str, Any]], fields: Any) -> None:
    """Write CSV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(fields)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-file", type=Path, default=DEFAULT_SOURCE_FILE)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = import_consumer_digital_services_scope_review(args.source_file)
    print("Consumer Digital Services scope manual review imported.")
    print("Source rows:", summary["source_row_count"])
    print("Manual scope counts:", summary["manual_effective_scope_counts"])
    print("Revenue product overrides:", summary["revenue_product_override_count"])
    print("Manual lane overrides:", summary["manual_lane_override_count"])
    print("Unresolved after import:", summary["unresolved_after_import"])


if __name__ == "__main__":
    main()
