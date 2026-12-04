"""Import fourth-pass Software pipeline improvement audit results."""

from __future__ import annotations

import argparse
import csv
import json
import shutil
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from build_software_subsector_pipeline import SOFTWARE_DIR, SOFTWARE_SERVICES_SECTOR_DIR
from icb_technology_taxonomy import BASE_DIR
from import_completed_subsector_manual_accuracy_review import CSV_FIELDS as MANUAL_ACCURACY_FIELDS
from import_completed_subsectors_manual_filled_review import REVENUE_OVERRIDE_FIELDS
from import_software_scope_review import (
    LANE_OVERRIDE_FIELDS,
    MANUAL_PRODUCT_REVIEW_FIELDS,
    REVENUE_PRODUCT_OVERRIDE_FIELDS,
    clean,
    clean_bool,
    clean_product_entities,
    clean_ticker,
    compact_join,
    parse_revenue_metric,
    split_values,
    stable_id,
    trim_sentence,
)


SUBSECTOR_CODE = "10101015"
SUBSECTOR_LABEL = "Software"
DEFAULT_SOURCE_FILE = Path.home() / "Downloads" / "software_pipeline_improvement_check_fourth_audit_completed_20260525.csv"

MANUAL_ACCURACY_JSON = SOFTWARE_DIR / "outputs" / "manual_accuracy_review_registry.json"
MANUAL_ACCURACY_CSV = SOFTWARE_DIR / "outputs" / "manual_accuracy_review_registry.csv"
MANUAL_REVENUE_TOP3_JSON = SOFTWARE_DIR / "outputs" / "manual_revenue_top3_overrides.json"
MANUAL_REVENUE_TOP3_CSV = SOFTWARE_DIR / "outputs" / "manual_revenue_top3_overrides.csv"
MANUAL_PRODUCT_REVIEW_JSON = SOFTWARE_DIR / "outputs" / "manual_product_review_overrides.json"
MANUAL_PRODUCT_REVIEW_CSV = SOFTWARE_DIR / "outputs" / "manual_product_review_overrides.csv"
MANUAL_LANE_OVERRIDE_JSON = SOFTWARE_DIR / "outputs" / "manual_software_lane_overrides.json"
MANUAL_LANE_OVERRIDE_CSV = SOFTWARE_DIR / "outputs" / "manual_software_lane_overrides.csv"
REVENUE_PRODUCT_OVERRIDE_JSON = SOFTWARE_DIR / "review" / "revenue_product_manual_overrides.json"
REVENUE_PRODUCT_OVERRIDE_CSV = SOFTWARE_DIR / "review" / "revenue_product_manual_overrides.csv"
FOURTH_AUDIT_JSON = SOFTWARE_DIR / "outputs" / "manual_fourth_audit_reasoning_overrides.json"
FOURTH_AUDIT_CSV = SOFTWARE_DIR / "outputs" / "manual_fourth_audit_reasoning_overrides.csv"
IMPORT_SUMMARY_JSON = SOFTWARE_DIR / "review" / "pipeline_improvement" / "software_fourth_audit_import_summary_20260525.json"

SECTOR_MANUAL_ACCURACY_JSON = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "software_manual_accuracy_review_registry.json"
SECTOR_MANUAL_ACCURACY_CSV = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "software_manual_accuracy_review_registry.csv"
SECTOR_MANUAL_REVENUE_TOP3_JSON = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "software_manual_revenue_top3_overrides.json"
SECTOR_MANUAL_REVENUE_TOP3_CSV = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "software_manual_revenue_top3_overrides.csv"
SECTOR_MANUAL_PRODUCT_REVIEW_JSON = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "software_manual_product_review_overrides.json"
SECTOR_MANUAL_PRODUCT_REVIEW_CSV = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "software_manual_product_review_overrides.csv"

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


def import_software_fourth_audit(source_file: Path = DEFAULT_SOURCE_FILE) -> dict[str, Any]:
    """Merge fourth-pass review rows into Software manual override assets."""
    source_file = source_file.expanduser().resolve()
    rows = load_csv(source_file)
    copy_source(source_file)

    fourth_records = [fourth_audit_record(row, source_file) for row in rows]
    manual_accuracy_records = [manual_accuracy_record(row, source_file) for row in rows]
    revenue_product_records = [revenue_product_override_record(row, source_file) for row in rows]
    revenue_top3_records = [manual_revenue_top3_record(row, source_file) for row in rows]
    product_review_records = [manual_product_review_record(row, source_file) for row in rows]
    lane_records = [lane_override_record(row, source_file) for row in rows if clean_bool(row.get("keep_in_software_scope"))]

    merged_manual_accuracy = merge_records(load_payload_records(MANUAL_ACCURACY_JSON), manual_accuracy_records, ["ticker", "source_subsector_code"])
    merged_revenue_product = merge_records(load_payload_records(REVENUE_PRODUCT_OVERRIDE_JSON), revenue_product_records, ["ticker"])
    merged_revenue_top3 = merge_records(load_payload_records(MANUAL_REVENUE_TOP3_JSON), revenue_top3_records, ["ticker", "active_subsector_code"])
    merged_product_review = merge_records(load_payload_records(MANUAL_PRODUCT_REVIEW_JSON), product_review_records, ["ticker", "source_subsector_code"])
    merged_lane_records = merge_records(load_payload_records(MANUAL_LANE_OVERRIDE_JSON), lane_records, ["ticker"])

    write_manual_accuracy(merged_manual_accuracy, source_file)
    write_revenue_product_overrides(merged_revenue_product, source_file)
    write_manual_revenue_top3(merged_revenue_top3, source_file)
    write_manual_product_reviews(merged_product_review, source_file)
    write_lane_overrides(merged_lane_records, source_file)
    write_fourth_audit_records(fourth_records, source_file)

    summary = {
        "import_id": "software_fourth_audit_import_v1",
        "status": "generated",
        "source_file": str(source_file),
        "source_row_count": len(rows),
        "review_decision_counts": dict(Counter(record["review_decision"] for record in fourth_records)),
        "issue_type_counts": dict(Counter(record["issue_type"] for record in fourth_records)),
        "risk_tier_counts": dict(Counter(record["audit_risk_tier"] for record in fourth_records)),
        "manual_accuracy_total_records": len(merged_manual_accuracy),
        "manual_revenue_top3_total_records": len(merged_revenue_top3),
        "revenue_product_override_total_records": len(merged_revenue_product),
        "fourth_audit_record_count": len(fourth_records),
        "outputs": {
            "manual_accuracy_json": str(MANUAL_ACCURACY_JSON.relative_to(BASE_DIR)),
            "manual_revenue_top3_json": str(MANUAL_REVENUE_TOP3_JSON.relative_to(BASE_DIR)),
            "revenue_product_override_json": str(REVENUE_PRODUCT_OVERRIDE_JSON.relative_to(BASE_DIR)),
            "manual_fourth_audit_json": str(FOURTH_AUDIT_JSON.relative_to(BASE_DIR)),
        },
    }
    write_json(IMPORT_SUMMARY_JSON, summary)
    return summary


def fourth_audit_record(row: dict[str, str], source_file: Path) -> dict[str, str]:
    """Normalize fourth-pass audit metadata for final display."""
    return {
        "ticker": clean_ticker(row.get("ticker")),
        "company_name": clean(row.get("company_name")),
        "issue_type": clean(row.get("issue_type")),
        "review_decision": clean(row.get("review_decision")),
        "keep_in_software_scope": bool_text(row.get("keep_in_software_scope")),
        "corrected_icb_bucket": clean(row.get("corrected_icb_bucket")),
        "corrected_software_lane": clean(row.get("corrected_software_lane")),
        "revenue_source_quality": clean(row.get("revenue_source_quality")),
        "review_confidence": clean(row.get("review_confidence")),
        "needs_numeric_followup_bool": bool_text(row.get("needs_numeric_followup_bool")),
        "core_software_peer_eligible": bool_text(row.get("core_software_peer_eligible")),
        "broad_software_computer_services_scope": bool_text(row.get("broad_software_computer_services_scope")),
        "audit_risk_tier": clean(row.get("audit_risk_tier")),
        "audit_issue_flags": clean(row.get("audit_issue_flags")),
        "pipeline_fix": clean(row.get("pipeline_fix")),
        "public_source_url": clean(row.get("public_source_url")),
        "expanded_recommendation": clean(row.get("expanded_recommendation")),
        "fourth_audit_change_note": clean(row.get("fourth_audit_change_note")),
        "reviewer_evidence_note": clean(row.get("reviewer_evidence_note")),
        "reviewed_at": clean(row.get("fourth_audit_at")) or clean(row.get("reviewed_at")) or date.today().isoformat(),
        "source_file": str(source_file),
    }


def manual_accuracy_record(row: dict[str, str], source_file: Path) -> dict[str, str]:
    """Convert fourth-pass review to shared manual accuracy schema."""
    policy = scope_policy(row)
    notes = compact_join(
        [
            f"fourth_audit_decision={clean(row.get('review_decision'))}",
            f"core_software_peer_eligible={bool_text(row.get('core_software_peer_eligible'))}",
            f"risk_tier={clean(row.get('audit_risk_tier'))}",
            f"issue_flags={clean(row.get('audit_issue_flags'))}",
            clean(row.get("reviewer_evidence_note")),
            clean(row.get("expanded_recommendation")),
        ]
    )
    return {
        "ticker": clean_ticker(row.get("ticker")),
        "company_name": clean(row.get("company_name")),
        "source_subsector_code": SUBSECTOR_CODE,
        "source_subsector_label": SUBSECTOR_LABEL,
        "source_smart_review_priority": clean(row.get("audit_risk_tier")),
        "source_pipeline_consistency_score": "",
        "manual_accuracy_review_status": policy["review_status"],
        "manual_accuracy_decision": policy["decision"],
        "manual_effective_scope_status": policy["scope"],
        "corrected_subsector_code": policy["corrected_code"],
        "corrected_subsector_label": policy["corrected_label"],
        "corrected_fit_status": policy["fit_status"],
        "manual_confidence": clean(row.get("review_confidence")),
        "review_severity": policy["severity"],
        "manual_evidence_summary": clean(row.get("reviewer_evidence_note")),
        "manual_issue_note": clean(row.get("audit_issue_flags")),
        "recommended_corrective_action_manual": notes,
        "source_urls": clean(row.get("public_source_url")),
        "source_ref_notes": compact_join(
            [
                f"source_file={source_file}",
                f"issue_type={clean(row.get('issue_type'))}",
                f"pipeline_fix={clean(row.get('pipeline_fix'))}",
                f"fourth_audit_at={clean(row.get('fourth_audit_at'))}",
            ]
        ),
        "second_pass_review_status": "software_scope_manual_review_deep_checked",
        "second_pass_change_type": policy["decision"],
        "second_pass_audit_note": notes,
        "second_pass_reviewer_confidence": clean(row.get("review_confidence")),
        "second_pass_needs_followup": "yes" if clean_bool(row.get("needs_numeric_followup_bool")) else "no",
        "third_pass_audit_verdict": "fourth_audit_reviewed",
        "third_pass_change_type": policy["decision"],
        "third_pass_final_decision": policy["decision"],
        "third_pass_final_subsector_code": policy["corrected_code"],
        "third_pass_final_subsector_label": policy["corrected_label"],
        "third_pass_final_fit_status": policy["fit_status"],
        "third_pass_audit_note": notes,
        "third_pass_confidence": clean(row.get("review_confidence")),
        "third_pass_needs_followup": "yes" if clean_bool(row.get("needs_numeric_followup_bool")) else "no",
        "third_pass_reviewed_at": clean(row.get("fourth_audit_at")) or clean(row.get("reviewed_at")) or date.today().isoformat(),
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
    }


def scope_policy(row: dict[str, str]) -> dict[str, str]:
    """Return completed-subsector scope policy from fourth-pass decisions."""
    decision = clean(row.get("review_decision")).upper()
    keep = clean_bool(row.get("keep_in_software_scope"))
    if not keep or decision == "EXCLUDE":
        return {
            "decision": "reclassify_out_of_current_subsector",
            "scope": "reclassify_out_of_current_subsector",
            "review_status": "manual_correction_required",
            "severity": "major",
            "corrected_code": "OUT_OF_SCOPE",
            "corrected_label": "Out of Core Software Scope",
            "fit_status": "exclude_from_software_scope",
        }
    if decision == "KEEP_WITH_CAVEAT":
        return {
            "decision": "keep_current_with_caveat",
            "scope": "current_subsector_validated",
            "review_status": "manual_validated_keep_with_caveat",
            "severity": "minor",
            "corrected_code": SUBSECTOR_CODE,
            "corrected_label": SUBSECTOR_LABEL,
            "fit_status": "broad_software_keep_with_caveat",
        }
    return {
        "decision": "keep_current",
        "scope": "current_subsector_validated",
        "review_status": "manual_validated_keep",
        "severity": "ok",
        "corrected_code": SUBSECTOR_CODE,
        "corrected_label": SUBSECTOR_LABEL,
        "fit_status": "core_software",
    }


def revenue_product_override_record(row: dict[str, str], source_file: Path) -> dict[str, Any]:
    """Build detailed revenue/product overrides from fourth-pass rows."""
    manual_decision = "reject" if not clean_bool(row.get("keep_in_software_scope")) else "replace"
    return {
        "ticker": clean_ticker(row.get("ticker")),
        "company_name": clean(row.get("company_name")),
        "manual_decision": manual_decision,
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
        "notes": clean(row.get("reviewer_evidence_note")),
        "source_urls": clean(row.get("public_source_url")),
        "verification_status": "fourth_audit_completed",
        "manual_confidence": clean(row.get("review_confidence")),
        "qa_action": clean(row.get("pipeline_fix")),
        "manual_anchor_fit_status": clean(row.get("review_decision")),
        "revenue_source_status": clean(row.get("revenue_source_quality")),
        "numeric_use_in_model": "needs_numeric_followup" if clean_bool(row.get("needs_numeric_followup_bool")) else "use_as_reviewed",
        "top_revenue_sources": [] if manual_decision == "reject" else manual_sources_for_row(row, source_file),
    }


def manual_sources_for_row(row: dict[str, str], source_file: Path) -> list[dict[str, Any]]:
    """Normalize fourth-pass source rows into top revenue sources."""
    sources = []
    source_url = clean(row.get("public_source_url"))
    for index in range(1, 4):
        name = clean(row.get(f"manual_source_{index}_name"))
        metric = clean(row.get(f"manual_source_{index}_revenue_or_metric"))
        products = clean_product_entities(split_values(row.get(f"manual_source_{index}_products")))
        if not name and not metric and not products:
            continue
        parsed = parse_revenue_metric(metric)
        evidence = {
            "source_id": "manual_software_fourth_audit",
            "local_text_path": str(source_file),
            "source_url": source_url,
            "evidence_role": "manual_fourth_audit_revenue_product_review",
            "snippet": compact_join([metric, row.get("reviewer_evidence_note")]),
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
                "extraction_method": "manual_software_fourth_audit_override",
                "confidence": clean(row.get("review_confidence")) or "manual_reviewed",
                "important_products": products,
                "important_product_records": [
                    product_record(row, product, name, evidence, index)
                    for product in products
                ],
                "evidence": [evidence],
                "review_note": clean(row.get("reviewer_evidence_note")),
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
    """Build one fourth-pass product record."""
    return {
        "product_id": stable_id(row.get("ticker"), source_name, product),
        "product_name": product,
        "product_description": product_description(row, product, source_name, source_index),
        "matched_terms": [product],
        "evidence": [evidence],
    }


def product_description(row: dict[str, str], product: str, source_name: str, source_index: int) -> str:
    """Return a concise product description from fourth-pass context."""
    return trim_sentence(
        f"{product} is mapped to {source_name or 'the reviewed software revenue source'} for "
        f"{clean(row.get('company_name'))}. Reviewer context: {clean(row.get('reviewer_evidence_note'))}",
        280,
    )


def manual_revenue_top3_record(row: dict[str, str], source_file: Path) -> dict[str, str]:
    """Build final-CSV top-3 revenue override from fourth-pass rows."""
    source_names = [clean(row.get(f"manual_source_{index}_name")) for index in range(1, 4)]
    source_names = [name for name in source_names if name]
    return {
        "ticker": clean_ticker(row.get("ticker")),
        "company_name": clean(row.get("company_name")),
        "active_subsector_code": SUBSECTOR_CODE,
        "active_subsector_label": SUBSECTOR_LABEL,
        "gap_priority": clean(row.get("audit_risk_tier")),
        "gap_reasons": clean(row.get("audit_issue_flags")),
        "existing_revenue_granularity": clean(row.get("current_status")),
        "manual_revenue_granularity": clean(row.get("revenue_source_quality")),
        "manual_source_1_revenue": clean(row.get("manual_source_1_revenue_or_metric")),
        "manual_source_2_revenue": clean(row.get("manual_source_2_revenue_or_metric")),
        "manual_source_3_revenue": clean(row.get("manual_source_3_revenue_or_metric")),
        "manual_source_urls": clean(row.get("public_source_url")),
        "manual_notes": compact_join([row.get("reviewer_evidence_note"), row.get("expanded_recommendation")]),
        "top_revenue_sources": " ; ".join(f"#{index + 1} {name}" for index, name in enumerate(source_names)),
        "llm_revenue_reasoning_result_status": "manual_fourth_audit_backfilled",
        "llm_revenue_reasoning_result_confidence": clean(row.get("review_confidence")),
        "llm_revenue_reasoning_result_summary": clean(row.get("reviewer_evidence_note")),
        "llm_revenue_reasoning_result_flags": clean(row.get("audit_issue_flags")),
        "manual_revenue_override_status": "manual_software_fourth_audit_applied",
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
    }


def manual_product_review_record(row: dict[str, str], source_file: Path) -> dict[str, str]:
    """Build product/entity additions from fourth-pass rows."""
    additions = []
    for index in range(1, 4):
        additions.extend(split_values(row.get(f"manual_source_{index}_products")))
    additions.append(clean(row.get("corrected_software_lane")))
    additions = clean_product_entities(additions)[:30]
    source_names = [clean(row.get(f"manual_source_{index}_name")) for index in range(1, 4)]
    return {
        "ticker": clean_ticker(row.get("ticker")),
        "company_name": clean(row.get("company_name")),
        "source_subsector_code": SUBSECTOR_CODE,
        "source_subsector_label": SUBSECTOR_LABEL,
        "manual_product_entity_additions": " | ".join(additions),
        "manual_product_entity_removals": "",
        "manual_source_urls": clean(row.get("public_source_url")),
        "manual_reviewer_notes": clean(row.get("reviewer_evidence_note")),
        "manual_revenue_source_override": " | ".join(name for name in source_names if name),
        "manual_comparable_notes": clean(row.get("expanded_recommendation")),
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
    }


def lane_override_record(row: dict[str, str], source_file: Path) -> dict[str, str]:
    """Persist corrected lane text for machine-learning seed assets."""
    return {
        "ticker": clean_ticker(row.get("ticker")),
        "company_name": clean(row.get("company_name")),
        "manual_product_lane": clean(row.get("corrected_software_lane")),
        "manual_product_lane_label": clean(row.get("corrected_software_lane")).replace("_", " ").title(),
        "manual_fit_status": clean(row.get("review_decision")),
        "manual_confidence": clean(row.get("review_confidence")),
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
        "manual_note": clean(row.get("reviewer_evidence_note")),
    }


def merge_records(
    existing: list[dict[str, Any]],
    updates: list[dict[str, Any]],
    key_fields: list[str],
) -> list[dict[str, Any]]:
    """Merge updates into existing records by stable keys."""
    merged: dict[tuple[str, ...], dict[str, Any]] = {}
    order: list[tuple[str, ...]] = []
    for record in existing + updates:
        key = tuple(str(record.get(field, "")).upper() for field in key_fields)
        if not all(key):
            continue
        if key not in merged:
            order.append(key)
        merged[key] = record
    return [merged[key] for key in order]


def write_manual_accuracy(records: list[dict[str, str]], source_file: Path) -> None:
    """Write merged manual accuracy registry."""
    payload = {
        "registry_id": "software_manual_accuracy_review_registry_v1",
        "status": "merged_with_fourth_audit",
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
    """Write merged detailed revenue/product overrides."""
    payload = {
        "override_id": "software_revenue_product_manual_overrides_v1",
        "status": "merged_with_fourth_audit",
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "record_count": len(records),
        "decision_counts": dict(Counter(record["manual_decision"] for record in records)),
        "records": records,
    }
    write_json(REVENUE_PRODUCT_OVERRIDE_JSON, payload)
    csv_rows = [{**record, "top_revenue_sources_json": json.dumps(record.get("top_revenue_sources", []), ensure_ascii=False)} for record in records]
    write_csv(REVENUE_PRODUCT_OVERRIDE_CSV, csv_rows, REVENUE_PRODUCT_OVERRIDE_FIELDS)


def write_manual_revenue_top3(records: list[dict[str, str]], source_file: Path) -> None:
    """Write merged top-3 revenue overrides."""
    payload = {
        "override_id": "software_manual_revenue_top3_overrides_v1",
        "status": "merged_with_fourth_audit",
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
    """Write merged product/entity manual review overrides."""
    payload = {
        "override_id": "software_manual_product_review_overrides_v1",
        "status": "merged_with_fourth_audit",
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
    """Write merged manual lane overrides."""
    payload = {
        "override_id": "software_manual_lane_overrides_v1",
        "status": "merged_with_fourth_audit",
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "record_count": len(records),
        "lane_counts": dict(Counter(record["manual_product_lane"] for record in records)),
        "records": records,
    }
    write_json(MANUAL_LANE_OVERRIDE_JSON, payload)
    write_csv(MANUAL_LANE_OVERRIDE_CSV, records, LANE_OVERRIDE_FIELDS)


def write_fourth_audit_records(records: list[dict[str, str]], source_file: Path) -> None:
    """Write fourth-pass audit display layer."""
    payload = {
        "override_id": "software_fourth_audit_reasoning_overrides_v1",
        "status": "generated",
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "record_count": len(records),
        "decision_counts": dict(Counter(record["review_decision"] for record in records)),
        "risk_tier_counts": dict(Counter(record["audit_risk_tier"] for record in records)),
        "records": records,
    }
    write_json(FOURTH_AUDIT_JSON, payload)
    write_csv(FOURTH_AUDIT_CSV, records, FOURTH_AUDIT_FIELDS)


def bool_text(value: Any) -> str:
    """Return TRUE/FALSE text for bool-like review cells."""
    return "TRUE" if clean_bool(value) else "FALSE"


def load_payload_records(path: Path) -> list[dict[str, Any]]:
    """Load records from a JSON payload."""
    if not path.exists():
        return []
    payload = load_json(path)
    return payload.get("records", [])


def copy_source(source_file: Path) -> None:
    """Copy source CSV into Software inputs and review folders."""
    for dest_dir in [SOFTWARE_DIR / "inputs", SOFTWARE_DIR / "review" / "pipeline_improvement"]:
        dest_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_file, dest_dir / source_file.name)


def load_csv(path: Path) -> list[dict[str, str]]:
    """Load CSV rows."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    """Write CSV with stable fields."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fieldnames})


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


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-file", type=Path, default=DEFAULT_SOURCE_FILE)
    return parser.parse_args()


def main() -> None:
    """CLI entry point."""
    args = parse_args()
    summary = import_software_fourth_audit(args.source_file)
    print("Software fourth audit imported.")
    print("Source rows:", summary["source_row_count"])
    print("Decision counts:", summary["review_decision_counts"])
    print("Risk tier counts:", summary["risk_tier_counts"])
    print("Output:", str(IMPORT_SUMMARY_JSON.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
