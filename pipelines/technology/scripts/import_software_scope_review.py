"""Import deep manual review results for the Software subsector."""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from build_software_subsector_pipeline import (
    LANE_DEFINITIONS,
    MANUAL_SOFTWARE_LANE_OVERRIDE_PATH,
    SOFTWARE_DIR,
    SOFTWARE_SERVICES_SECTOR_DIR,
)
from icb_technology_taxonomy import BASE_DIR
from import_completed_subsector_manual_accuracy_review import CSV_FIELDS as MANUAL_ACCURACY_FIELDS
from import_completed_subsectors_manual_filled_review import REVENUE_OVERRIDE_FIELDS


SUBSECTOR_CODE = "10101015"
SUBSECTOR_LABEL = "Software"
CONSUMER_DIGITAL_CODE = "10101020"
CONSUMER_DIGITAL_LABEL = "Consumer Digital Services"

DEFAULT_SOURCE_FILE = Path.home() / "Downloads" / "software_scope_manual_review_deep_checked_20260525.csv"
DEFAULT_HIGH_PRIORITY_FILE = Path.home() / "Downloads" / "software_high_priority_manual_review_deep_checked_20260525.csv"

MANUAL_ACCURACY_JSON = SOFTWARE_DIR / "outputs" / "manual_accuracy_review_registry.json"
MANUAL_ACCURACY_CSV = SOFTWARE_DIR / "outputs" / "manual_accuracy_review_registry.csv"
MANUAL_REVENUE_TOP3_JSON = SOFTWARE_DIR / "outputs" / "manual_revenue_top3_overrides.json"
MANUAL_REVENUE_TOP3_CSV = SOFTWARE_DIR / "outputs" / "manual_revenue_top3_overrides.csv"
MANUAL_PRODUCT_REVIEW_JSON = SOFTWARE_DIR / "outputs" / "manual_product_review_overrides.json"
MANUAL_PRODUCT_REVIEW_CSV = SOFTWARE_DIR / "outputs" / "manual_product_review_overrides.csv"
REVENUE_PRODUCT_OVERRIDE_JSON = SOFTWARE_DIR / "review" / "revenue_product_manual_overrides.json"
REVENUE_PRODUCT_OVERRIDE_CSV = SOFTWARE_DIR / "review" / "revenue_product_manual_overrides.csv"
IMPORT_SUMMARY_JSON = SOFTWARE_DIR / "review" / "software_scope_manual_review_import_summary.json"
POST_IMPORT_UNRESOLVED_CSV = SOFTWARE_DIR / "review" / "software_scope_post_manual_unresolved_queue.csv"
RULE_LEARNING_DIR = SOFTWARE_DIR / "review" / "machine_rule_learning"
RULE_LEARNING_SUMMARY_JSON = RULE_LEARNING_DIR / "software_rule_learning_summary_20260525.json"
RULEBOOK_JSON = RULE_LEARNING_DIR / "software_rulebook_seed_20260525.json"

SECTOR_MANUAL_ACCURACY_JSON = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "software_manual_accuracy_review_registry.json"
SECTOR_MANUAL_ACCURACY_CSV = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "software_manual_accuracy_review_registry.csv"
SECTOR_MANUAL_REVENUE_TOP3_JSON = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "software_manual_revenue_top3_overrides.json"
SECTOR_MANUAL_REVENUE_TOP3_CSV = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "software_manual_revenue_top3_overrides.csv"
SECTOR_MANUAL_PRODUCT_REVIEW_JSON = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "software_manual_product_review_overrides.json"
SECTOR_MANUAL_PRODUCT_REVIEW_CSV = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "software_manual_product_review_overrides.csv"

REVENUE_PRODUCT_OVERRIDE_FIELDS = [
    "ticker",
    "company_name",
    "manual_decision",
    "source_file",
    "reviewed_at",
    "notes",
    "source_urls",
    "verification_status",
    "manual_confidence",
    "qa_action",
    "manual_anchor_fit_status",
    "revenue_source_status",
    "numeric_use_in_model",
    "top_revenue_sources_json",
]

MANUAL_PRODUCT_REVIEW_FIELDS = [
    "ticker",
    "company_name",
    "source_subsector_code",
    "source_subsector_label",
    "manual_product_entity_additions",
    "manual_product_entity_removals",
    "manual_source_urls",
    "manual_reviewer_notes",
    "manual_revenue_source_override",
    "manual_comparable_notes",
    "source_file",
    "reviewed_at",
]

LANE_OVERRIDE_FIELDS = [
    "ticker",
    "company_name",
    "manual_product_lane",
    "manual_product_lane_label",
    "manual_fit_status",
    "manual_confidence",
    "source_file",
    "reviewed_at",
    "manual_note",
]


def import_software_scope_review(
    source_file: Path = DEFAULT_SOURCE_FILE,
    high_priority_file: Path | None = DEFAULT_HIGH_PRIORITY_FILE,
) -> dict[str, Any]:
    """Import analyst-reviewed Software scope and revenue corrections."""
    source_file = source_file.expanduser().resolve()
    rows = load_csv(source_file)
    if high_priority_file and high_priority_file.exists():
        high_priority_file = high_priority_file.expanduser().resolve()
        copy_source(high_priority_file)
    copy_source(source_file)

    records = [manual_accuracy_record(row, source_file) for row in rows]
    revenue_product_records = [revenue_product_override_record(row, source_file) for row in rows]
    revenue_top3_records = [manual_revenue_top3_record(row, source_file) for row in rows]
    product_review_records = [manual_product_review_record(row, source_file) for row in rows]
    lane_override_records = [record for row in rows if (record := lane_override_record(row, source_file))]
    unresolved_rows = [row for row in rows if is_unresolved(row)]

    write_manual_accuracy(records, source_file)
    write_revenue_product_overrides(revenue_product_records, source_file)
    write_manual_revenue_top3(revenue_top3_records, source_file)
    write_manual_product_reviews(product_review_records, source_file)
    write_lane_overrides(lane_override_records, source_file)
    write_csv(POST_IMPORT_UNRESOLVED_CSV, unresolved_rows, rows[0].keys() if rows else [])
    write_rule_learning_assets(records, lane_override_records, rows, source_file)

    summary = {
        "import_id": "software_scope_manual_review_import_v1",
        "status": "generated",
        "source_file": str(source_file),
        "high_priority_file": str(high_priority_file) if high_priority_file else "",
        "source_row_count": len(rows),
        "manual_accuracy_record_count": len(records),
        "manual_accuracy_decision_counts": dict(Counter(record["manual_accuracy_decision"] for record in records)),
        "manual_effective_scope_counts": dict(Counter(record["manual_effective_scope_status"] for record in records)),
        "reviewer_final_decision_counts": dict(Counter(clean_code(row.get("reviewer_final_decision")) for row in rows)),
        "reviewer_business_lane_counts": dict(Counter(clean_code(row.get("reviewer_business_lane")) for row in rows)),
        "revenue_product_override_count": len(revenue_product_records),
        "manual_revenue_top3_record_count": len(revenue_top3_records),
        "manual_product_review_record_count": len(product_review_records),
        "manual_lane_override_count": len(lane_override_records),
        "unresolved_after_import": len(unresolved_rows),
        "outputs": {
            "manual_accuracy_json": str(MANUAL_ACCURACY_JSON.relative_to(BASE_DIR)),
            "revenue_product_manual_overrides": str(REVENUE_PRODUCT_OVERRIDE_JSON.relative_to(BASE_DIR)),
            "manual_revenue_top3": str(MANUAL_REVENUE_TOP3_JSON.relative_to(BASE_DIR)),
            "manual_product_review_overrides": str(MANUAL_PRODUCT_REVIEW_JSON.relative_to(BASE_DIR)),
            "manual_lane_overrides": str(MANUAL_SOFTWARE_LANE_OVERRIDE_PATH.relative_to(BASE_DIR)),
            "rulebook_seed": str(RULEBOOK_JSON.relative_to(BASE_DIR)),
            "post_import_unresolved": str(POST_IMPORT_UNRESOLVED_CSV.relative_to(BASE_DIR)),
        },
    }
    write_json(IMPORT_SUMMARY_JSON, summary)
    return summary


def manual_accuracy_record(row: dict[str, str], source_file: Path) -> dict[str, str]:
    """Convert one reviewed row to the shared manual accuracy schema."""
    ticker = clean_ticker(row.get("ticker"))
    policy = manual_policy(row)
    action_note = compact_join(
        [
            f"reviewer_final_decision={clean(row.get('reviewer_final_decision'))}",
            f"reviewer_business_lane={clean(row.get('reviewer_business_lane'))}",
            f"revenue_source_status={clean(row.get('reviewer_revenue_source_status'))}",
            clean(row.get("reviewer_notes")),
        ]
    )
    source_ref_notes = compact_join(
        [
            f"source_file={source_file}",
            f"review_bucket={clean(row.get('review_bucket'))}",
            f"review_priority={clean(row.get('review_priority'))}",
            f"completion_status={clean(row.get('reviewer_completion_status'))}",
            f"reviewer_completed_at={clean(row.get('reviewer_completed_at'))}",
        ]
    )
    return {
        "ticker": ticker,
        "company_name": clean(row.get("company_name")),
        "source_subsector_code": SUBSECTOR_CODE,
        "source_subsector_label": SUBSECTOR_LABEL,
        "source_smart_review_priority": clean(row.get("review_priority")),
        "source_pipeline_consistency_score": "",
        "manual_accuracy_review_status": policy["review_status"],
        "manual_accuracy_decision": policy["decision"],
        "manual_effective_scope_status": policy["scope"],
        "corrected_subsector_code": policy["corrected_code"],
        "corrected_subsector_label": policy["corrected_label"],
        "corrected_fit_status": clean(row.get("reviewer_corrected_fit_status")),
        "manual_confidence": clean(row.get("reviewer_confidence")),
        "review_severity": policy["severity"],
        "manual_evidence_summary": compact_join([row.get("reviewer_notes"), row.get("product_entity_descriptions")]),
        "manual_issue_note": clean(row.get("risk_flags")),
        "recommended_corrective_action_manual": action_note,
        "source_urls": clean(row.get("reviewer_source_url")),
        "source_ref_notes": source_ref_notes,
        "second_pass_review_status": "software_scope_manual_review_deep_checked",
        "second_pass_change_type": policy["decision"],
        "second_pass_audit_note": action_note,
        "second_pass_reviewer_confidence": clean(row.get("reviewer_confidence")),
        "second_pass_needs_followup": "no" if not is_unresolved(row) else "yes",
        "third_pass_audit_verdict": "reviewed",
        "third_pass_change_type": policy["decision"],
        "third_pass_final_decision": policy["decision"],
        "third_pass_final_subsector_code": policy["corrected_code"],
        "third_pass_final_subsector_label": policy["corrected_label"],
        "third_pass_final_fit_status": clean(row.get("reviewer_corrected_fit_status")),
        "third_pass_audit_note": action_note,
        "third_pass_confidence": clean(row.get("reviewer_confidence")),
        "third_pass_needs_followup": "no" if not is_unresolved(row) else "yes",
        "third_pass_reviewed_at": clean(row.get("reviewer_completed_at")) or date.today().isoformat(),
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
    }


def manual_policy(row: dict[str, str]) -> dict[str, str]:
    """Map reviewer decisions to the shared completed-subsector policy fields."""
    decision = clean_code(row.get("reviewer_final_decision"))
    active = clean_bool(row.get("reviewer_keep_in_active_display"))
    lane = clean_code(row.get("reviewer_business_lane"))
    if not active or decision == "exclude_from_core_software":
        return {
            "decision": "reclassify_out_of_current_subsector",
            "scope": "reclassify_out_of_current_subsector",
            "review_status": "manual_correction_required",
            "severity": "major",
            "corrected_code": "OUT_OF_SCOPE",
            "corrected_label": "Out of Core Software Scope",
        }
    if lane == "consumer_digital_services":
        return {
            "decision": "downgrade_to_adjacent_product_fit",
            "scope": "current_subsector_adjacent_reference",
            "review_status": "manual_validated_adjacent_reference",
            "severity": "minor",
            "corrected_code": CONSUMER_DIGITAL_CODE,
            "corrected_label": CONSUMER_DIGITAL_LABEL,
        }
    return {
        "decision": "keep_current",
        "scope": "current_subsector_validated",
        "review_status": "manual_validated_keep",
        "severity": "ok" if decision == "confirm_current" else "minor",
        "corrected_code": SUBSECTOR_CODE,
        "corrected_label": SUBSECTOR_LABEL,
    }


def revenue_product_override_record(row: dict[str, str], source_file: Path) -> dict[str, Any]:
    """Build a detailed revenue/product override for revenue_product_map.json."""
    active = clean_bool(row.get("reviewer_keep_in_active_display"))
    return {
        "ticker": clean_ticker(row.get("ticker")),
        "company_name": clean(row.get("company_name")),
        "manual_decision": "replace" if active else "reject",
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
        "notes": clean(row.get("reviewer_notes")),
        "source_urls": clean(row.get("reviewer_source_url")),
        "verification_status": clean(row.get("reviewer_completion_status")),
        "manual_confidence": clean(row.get("reviewer_confidence")),
        "qa_action": clean(row.get("reviewer_final_decision")),
        "manual_anchor_fit_status": clean(row.get("reviewer_corrected_fit_status")),
        "revenue_source_status": clean(row.get("reviewer_revenue_source_status")),
        "numeric_use_in_model": revenue_numeric_use(row),
        "top_revenue_sources": manual_sources_for_row(row, source_file),
    }


def manual_sources_for_row(row: dict[str, str], source_file: Path) -> list[dict[str, Any]]:
    """Normalize reviewer-corrected top revenue sources."""
    sources = []
    source_url = clean(row.get("reviewer_source_url"))
    for index in range(1, 4):
        name = clean(row.get(f"reviewer_corrected_source_{index}_name") or row.get(f"source_{index}_name"))
        metric = clean(row.get(f"reviewer_corrected_source_{index}_revenue_or_metric") or row.get(f"source_{index}_revenue"))
        if not name and not metric:
            continue
        parsed = parse_revenue_metric(metric)
        products = product_candidates_for_source(row, index, name)
        evidence = {
            "source_id": "manual_software_scope_review",
            "local_text_path": str(source_file),
            "source_url": source_url,
            "evidence_role": "manual_software_revenue_product_review",
            "snippet": compact_join([metric, row.get("reviewer_notes")]),
        }
        sources.append(
            {
                "rank": index,
                "source_name": name or f"Manual source {index}",
                "revenue": parsed["revenue"],
                "revenue_currency": parsed["revenue_currency"],
                "revenue_unit": parsed["revenue_unit"],
                "revenue_percent": parsed["revenue_percent"],
                "revenue_known": parsed["revenue"] is not None or parsed["revenue_percent"] is not None,
                "revenue_display": metric,
                "extraction_method": "manual_software_scope_review_override",
                "confidence": clean(row.get("reviewer_confidence")) or "manual_reviewed",
                "important_products": products,
                "important_product_records": [
                    product_record(row, product, name, evidence, index)
                    for product in products
                ],
                "evidence": [evidence],
                "review_note": clean(row.get("reviewer_notes")),
            }
        )
    return sources


def product_record(
    row: dict[str, str],
    product: str,
    source_name: str,
    evidence: dict[str, str],
    source_index: int,
) -> dict[str, Any]:
    """Build one manual product record."""
    return {
        "product_id": stable_id(row.get("ticker"), source_name, product),
        "product_name": product,
        "product_description": product_description(row, product, source_name, source_index),
        "matched_terms": [product],
        "evidence": [evidence],
    }


def product_description(row: dict[str, str], product: str, source_name: str, source_index: int) -> str:
    """Return a compact product description from reviewer context."""
    explicit = split_values(row.get(f"source_{source_index}_product_descriptions"))
    explicit.extend(split_values(row.get("product_entity_descriptions")))
    for description in explicit:
        if product.lower() in description.lower() or len(explicit) == 1:
            return trim_sentence(description, 300)
    lane = clean(row.get("reviewer_business_lane"))
    return trim_sentence(
        f"{product} is tied to {source_name or 'the reviewed software revenue source'} for {clean(row.get('company_name'))}. Manual lane: {lane}.",
        300,
    )


def manual_revenue_top3_record(row: dict[str, str], source_file: Path) -> dict[str, str]:
    """Build final-CSV manual top-3 revenue source override."""
    source_names = [
        clean(row.get(f"reviewer_corrected_source_{index}_name") or row.get(f"source_{index}_name"))
        for index in range(1, 4)
    ]
    source_names = [name for name in source_names if name]
    return {
        "ticker": clean_ticker(row.get("ticker")),
        "company_name": clean(row.get("company_name")),
        "active_subsector_code": SUBSECTOR_CODE,
        "active_subsector_label": SUBSECTOR_LABEL,
        "gap_priority": clean(row.get("review_priority")),
        "gap_reasons": clean(row.get("risk_flags")),
        "existing_revenue_granularity": clean(row.get("revenue_context_status")),
        "manual_revenue_granularity": clean(row.get("reviewer_revenue_source_status")),
        "manual_source_1_revenue": clean(row.get("reviewer_corrected_source_1_revenue_or_metric")),
        "manual_source_2_revenue": clean(row.get("reviewer_corrected_source_2_revenue_or_metric")),
        "manual_source_3_revenue": clean(row.get("reviewer_corrected_source_3_revenue_or_metric")),
        "manual_source_urls": clean(row.get("reviewer_source_url")),
        "manual_notes": clean(row.get("reviewer_notes")),
        "top_revenue_sources": " ; ".join(f"#{index + 1} {name}" for index, name in enumerate(source_names)),
        "llm_revenue_reasoning_result_status": "",
        "llm_revenue_reasoning_result_confidence": "",
        "llm_revenue_reasoning_result_summary": "",
        "llm_revenue_reasoning_result_flags": "",
        "manual_revenue_override_status": "manual_software_scope_review_applied",
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
    }


def manual_product_review_record(row: dict[str, str], source_file: Path) -> dict[str, str]:
    """Build product/entity additions from the manual review."""
    additions = []
    additions.extend(split_values(row.get("product_entities")))
    additions.extend(split_values(row.get("reviewer_business_lane")))
    for index in range(1, 4):
        additions.extend(product_candidates_for_source(row, index, clean(row.get(f"reviewer_corrected_source_{index}_name"))))
    additions = clean_product_entities(additions)[:25]
    source_names = [
        clean(row.get(f"reviewer_corrected_source_{index}_name") or row.get(f"source_{index}_name"))
        for index in range(1, 4)
    ]
    return {
        "ticker": clean_ticker(row.get("ticker")),
        "company_name": clean(row.get("company_name")),
        "source_subsector_code": SUBSECTOR_CODE,
        "source_subsector_label": SUBSECTOR_LABEL,
        "manual_product_entity_additions": " | ".join(additions),
        "manual_product_entity_removals": "",
        "manual_source_urls": clean(row.get("reviewer_source_url")),
        "manual_reviewer_notes": clean(row.get("reviewer_notes")),
        "manual_revenue_source_override": " | ".join(name for name in source_names if name),
        "manual_comparable_notes": clean(row.get("reviewer_corrected_fit_status")),
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
    }


def lane_override_record(row: dict[str, str], source_file: Path) -> dict[str, str] | None:
    """Return one machine-learnable lane override if the lane is supported."""
    lane = clean_code(row.get("reviewer_business_lane"))
    if lane not in LANE_DEFINITIONS or not clean_bool(row.get("reviewer_keep_in_active_display")):
        return None
    return {
        "ticker": clean_ticker(row.get("ticker")),
        "company_name": clean(row.get("company_name")),
        "manual_product_lane": lane,
        "manual_product_lane_label": LANE_DEFINITIONS[lane]["label"],
        "manual_fit_status": clean(row.get("reviewer_corrected_fit_status")),
        "manual_confidence": clean(row.get("reviewer_confidence")),
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
        "manual_note": clean(row.get("reviewer_notes")),
    }


def write_manual_accuracy(records: list[dict[str, str]], source_file: Path) -> None:
    """Write local Software manual accuracy registry."""
    payload = {
        "registry_id": "software_manual_accuracy_review_registry_v1",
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
        "override_id": "software_revenue_product_manual_overrides_v1",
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
        "override_id": "software_manual_revenue_top3_overrides_v1",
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
        "override_id": "software_manual_product_review_overrides_v1",
        "status": "generated_from_deep_manual_review",
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "record_count": len(records),
        "records": records,
    }
    write_json(MANUAL_PRODUCT_REVIEW_JSON, payload)
    write_json(SECTOR_MANUAL_PRODUCT_REVIEW_JSON, payload)
    write_csv(MANUAL_PRODUCT_REVIEW_CSV, records, MANUAL_PRODUCT_REVIEW_FIELDS)
    write_csv(SECTOR_MANUAL_PRODUCT_REVIEW_CSV, records, MANUAL_PRODUCT_REVIEW_FIELDS)


def write_lane_overrides(records: list[dict[str, str]], source_file: Path) -> None:
    """Write machine-learnable manual lane overrides."""
    payload = {
        "override_id": "software_manual_lane_overrides_v1",
        "status": "generated_from_deep_manual_review",
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "record_count": len(records),
        "lane_counts": dict(Counter(record["manual_product_lane"] for record in records)),
        "records": records,
    }
    write_json(MANUAL_SOFTWARE_LANE_OVERRIDE_PATH, payload)
    write_csv(SOFTWARE_DIR / "outputs" / "manual_software_lane_overrides.csv", records, LANE_OVERRIDE_FIELDS)


def write_rule_learning_assets(
    records: list[dict[str, str]],
    lane_records: list[dict[str, str]],
    source_rows: list[dict[str, str]],
    source_file: Path,
) -> None:
    """Write a compact rulebook seed from manual review decisions."""
    RULE_LEARNING_DIR.mkdir(parents=True, exist_ok=True)
    active_false = [
        {
            "ticker": record["ticker"],
            "company_name": record["company_name"],
            "fit_status": record["corrected_fit_status"],
            "reason": record["third_pass_audit_note"],
        }
        for record in records
        if record["manual_effective_scope_status"] == "reclassify_out_of_current_subsector"
    ]
    future_lane = [
        {
            "ticker": clean_ticker(row.get("ticker")),
            "company_name": clean(row.get("company_name")),
            "reviewer_business_lane": clean(row.get("reviewer_business_lane")),
            "reviewer_corrected_fit_status": clean(row.get("reviewer_corrected_fit_status")),
            "reviewer_notes": clean(row.get("reviewer_notes")),
        }
        for row in source_rows
        if clean_code(row.get("reviewer_business_lane")) not in LANE_DEFINITIONS
        and clean_bool(row.get("reviewer_keep_in_active_display"))
    ]
    rulebook = {
        "rulebook_id": "software_manual_rulebook_seed_20260525",
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "manual_lane_override_count": len(lane_records),
        "manual_lane_overrides": lane_records,
        "exclude_from_core_software_rules": active_false,
        "future_or_adjacent_lane_records": future_lane,
    }
    summary = {
        "summary_id": "software_rule_learning_summary_20260525",
        "source_file": str(source_file),
        "lane_override_count": len(lane_records),
        "lane_counts": dict(Counter(record["manual_product_lane"] for record in lane_records)),
        "exclude_from_core_software_count": len(active_false),
        "future_or_adjacent_lane_count": len(future_lane),
        "completion_status_counts": dict(Counter(clean(row.get("reviewer_completion_status")) for row in source_rows)),
    }
    write_json(RULEBOOK_JSON, rulebook)
    write_json(RULE_LEARNING_SUMMARY_JSON, summary)


def product_candidates_for_source(row: dict[str, str], index: int, source_name: str) -> list[str]:
    """Return product/source candidates from reviewer-corrected fields."""
    values = [source_name, row.get("reviewer_business_lane", "")]
    values.extend(split_values(row.get(f"source_{index}_products")))
    values.extend(split_values(row.get("product_entities")))
    return clean_product_entities(values)[:8]


def clean_product_entities(values: list[Any]) -> list[str]:
    """Clean noisy manual product/entity candidates."""
    output = []
    for value in values:
        text = clean(value)
        text = re.sub(r"\brevenue$", "", text, flags=re.IGNORECASE).strip(" -:/")
        text = text.replace("_", " ")
        if is_low_value_product_entity(text):
            continue
        output.append(text)
    return dedupe_text(output)


def is_low_value_product_entity(value: str) -> bool:
    """Return whether a product candidate is too generic or financial."""
    text = clean(value)
    lowered = text.lower()
    if len(text) < 3:
        return True
    if lowered in {"revenue", "other", "software", "subscription", "services", "product", "products"}:
        return True
    if re.search(r"not_core|not core|not software|non software|no reliable|not separately|residual", lowered):
        return True
    if re.search(r"revenue reported|total revenue|% of total|approx\.?|q[1-4]\s+20\d{2}|fy20\d{2}", lowered):
        return True
    return False


def revenue_numeric_use(row: dict[str, str]) -> str:
    """Return a compact numeric-use label from revenue status."""
    status = clean_code(row.get("reviewer_revenue_source_status"))
    if "not_core" in status or "precommercial" in status:
        return "do_not_use_as_core_product_revenue"
    if "no_product_split" in status or "single_revenue" in status:
        return "use_as_segment_or_single_source_only"
    if "no_clean_numeric" in status:
        return "use_source_names_no_numeric_split"
    return "use_as_reviewed"


def parse_revenue_metric(value: str) -> dict[str, Any]:
    """Parse a loose analyst metric into optional numeric fields."""
    text = clean(value)
    lowered = text.lower()
    percent_match = re.search(r"(-?\d+(?:\.\d+)?)\s*%", text)
    amount_match = re.search(r"(?<!\d)(-?\d[\d,]*(?:\.\d+)?)\s*(?:m|mm|million|millions|b|bn|billion|billions|k|thousand|thousands)?", text, re.IGNORECASE)
    unit = ""
    if re.search(r"\b(b|bn|billion|billions)\b", lowered):
        unit = "billions"
    elif re.search(r"\b(k|thousand|thousands)\b", lowered):
        unit = "thousands"
    elif re.search(r"\b(m|mm|million|millions)\b", lowered) or "$" in text or "us$" in lowered:
        unit = "millions"
    currency = ""
    if "$" in text or "usd" in lowered or "us$" in lowered:
        currency = "USD"
    elif "c$" in lowered or "cad" in lowered:
        currency = "CAD"
    return {
        "revenue": parse_number(amount_match.group(1)) if amount_match and (currency or unit) else None,
        "revenue_currency": currency,
        "revenue_unit": unit,
        "revenue_percent": parse_number(percent_match.group(1)) if percent_match else None,
    }


def is_unresolved(row: dict[str, str]) -> bool:
    """Return whether a row remains unresolved after manual review."""
    completion = clean_code(row.get("reviewer_completion_status"))
    decision = clean_code(row.get("reviewer_final_decision"))
    return not completion.startswith("completed") or not decision


def copy_source(path: Path) -> None:
    """Copy reviewed source files into Software inputs/review folders."""
    for directory in (SOFTWARE_DIR / "inputs", SOFTWARE_DIR / "review"):
        directory.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, directory / path.name)


def split_values(value: Any) -> list[str]:
    """Split pipe, semicolon, and selected comma-delimited values."""
    raw = clean(value)
    if not raw:
        return []
    parts = re.split(r"\s*\|\s*|\s*;\s*|,(?=\s*[A-Z0-9])", raw)
    return [part.strip(" -:/") for part in parts if part.strip(" -:/")]


def dedupe_text(values: list[Any]) -> list[str]:
    """Dedupe normalized strings while preserving order."""
    seen = set()
    output = []
    for value in values:
        text = clean(value)
        if not text or text.lower() in seen:
            continue
        seen.add(text.lower())
        output.append(text)
    return output


def stable_id(*parts: Any) -> str:
    """Build a stable id from text parts."""
    text = "_".join(clean(part).lower() for part in parts if clean(part))
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return text[:180] or "manual_product"


def trim_sentence(value: Any, limit: int) -> str:
    """Trim text to a readable sentence."""
    text = clean(value)
    if len(text) <= limit:
        return text
    return text[: limit - 1].rsplit(" ", 1)[0] + "."


def compact_join(values: list[Any]) -> str:
    """Join non-empty text snippets."""
    return " | ".join(dedupe_text(list(values)))


def parse_number(value: Any) -> float | None:
    """Parse a number string."""
    try:
        return float(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return None


def clean_bool(value: Any) -> bool:
    """Parse reviewer booleans."""
    return clean_code(value) in {"true", "yes", "y", "1", "keep", "active"}


def clean_ticker(value: Any) -> str:
    """Clean ticker text."""
    return clean(value).upper()


def clean_code(value: Any) -> str:
    """Normalize code-like text."""
    return re.sub(r"[^a-z0-9]+", "_", clean(value).lower()).strip("_")


def clean(value: Any) -> str:
    """Normalize a text cell."""
    return " ".join(str(value or "").replace("\n", " ").split()).strip()


def load_csv(path: Path) -> list[dict[str, str]]:
    """Load CSV rows."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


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
    parser.add_argument("--high-priority-file", type=Path, default=DEFAULT_HIGH_PRIORITY_FILE)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = import_software_scope_review(args.source_file, args.high_priority_file)
    print("Software scope manual review imported.")
    print("Source rows:", summary["source_row_count"])
    print("Manual scope counts:", summary["manual_effective_scope_counts"])
    print("Revenue product overrides:", summary["revenue_product_override_count"])
    print("Manual lane overrides:", summary["manual_lane_override_count"])
    print("Unresolved after import:", summary["unresolved_after_import"])


if __name__ == "__main__":
    main()
