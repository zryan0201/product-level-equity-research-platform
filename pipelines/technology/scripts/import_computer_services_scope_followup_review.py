"""Import the Computer Services scope follow-up review into pipeline registries."""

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

from build_computer_services_subsector_pipeline import COMPUTER_SERVICES_DIR, SOFTWARE_SERVICES_SECTOR_DIR
from icb_technology_taxonomy import BASE_DIR
from import_completed_subsector_manual_accuracy_review import CSV_FIELDS as MANUAL_ACCURACY_FIELDS
from import_completed_subsectors_manual_filled_review import REVENUE_OVERRIDE_FIELDS
from import_computer_services_manual_review import (
    MANUAL_PRODUCT_REVIEW_CSV,
    MANUAL_PRODUCT_REVIEW_JSON,
    MANUAL_REVENUE_TOP3_CSV,
    MANUAL_REVENUE_TOP3_JSON,
    REVENUE_PRODUCT_OVERRIDE_JSON,
    SECTOR_MANUAL_ACCURACY_CSV,
    SECTOR_MANUAL_ACCURACY_JSON,
    SECTOR_MANUAL_PRODUCT_REVIEW_CSV,
    SECTOR_MANUAL_PRODUCT_REVIEW_JSON,
    SECTOR_MANUAL_REVENUE_TOP3_CSV,
    SECTOR_MANUAL_REVENUE_TOP3_JSON,
    SUBSECTOR_CODE,
    SUBSECTOR_LABEL,
    clean,
    clean_code,
    clean_ticker,
    compact_join,
    dedupe_text,
    first_url,
    load_company_names,
    load_json,
    manual_products,
    parse_revenue_metric,
    stable_id,
    trim_sentence,
    write_csv,
    write_json,
)


DEFAULT_SOURCE_FILE = Path.home() / "Downloads" / "computer_services_scope_followup_review_completed_20260524.csv"
PROJECT_SOURCE_COPY = COMPUTER_SERVICES_DIR / "inputs" / "computer_services_scope_followup_review_completed_20260524.csv"
REVIEW_SOURCE_COPY = COMPUTER_SERVICES_DIR / "review" / "computer_services_scope_followup_review_completed_20260524.csv"

MANUAL_ACCURACY_JSON = COMPUTER_SERVICES_DIR / "outputs" / "manual_accuracy_review_registry.json"
MANUAL_ACCURACY_CSV = COMPUTER_SERVICES_DIR / "outputs" / "manual_accuracy_review_registry.csv"

FOLLOWUP_IMPORT_SUMMARY_JSON = COMPUTER_SERVICES_DIR / "review" / "computer_services_scope_followup_import_summary.json"
FOLLOWUP_UNRESOLVED_CSV = COMPUTER_SERVICES_DIR / "review" / "computer_services_scope_followup_post_import_unresolved.csv"

DECISION_POLICY = {
    "keep_core_peer": {
        "decision": "keep_current",
        "scope": "current_subsector_validated",
        "review_status": "manual_validated_keep",
        "fit_status": "core",
        "severity": "ok",
        "corrected_code": SUBSECTOR_CODE,
        "corrected_label": SUBSECTOR_LABEL,
    },
    "confirmed_keep_core": {
        "decision": "keep_current",
        "scope": "current_subsector_validated",
        "review_status": "manual_validated_keep",
        "fit_status": "core",
        "severity": "ok",
        "corrected_code": SUBSECTOR_CODE,
        "corrected_label": SUBSECTOR_LABEL,
    },
    "keep_partial_peer": {
        "decision": "keep_current",
        "scope": "current_subsector_validated",
        "review_status": "manual_validated_keep",
        "fit_status": "partial",
        "severity": "ok",
        "corrected_code": SUBSECTOR_CODE,
        "corrected_label": SUBSECTOR_LABEL,
    },
    "confirmed_keep_partial": {
        "decision": "keep_current",
        "scope": "current_subsector_validated",
        "review_status": "manual_validated_keep",
        "fit_status": "partial",
        "severity": "ok",
        "corrected_code": SUBSECTOR_CODE,
        "corrected_label": SUBSECTOR_LABEL,
    },
    "keep_adjacent_reference": {
        "decision": "downgrade_to_adjacent_product_fit",
        "scope": "current_subsector_adjacent_reference",
        "review_status": "manual_validated_adjacent_reference",
        "fit_status": "adjacent",
        "severity": "minor",
        "corrected_code": SUBSECTOR_CODE,
        "corrected_label": SUBSECTOR_LABEL,
    },
    "corrected_keep_adjacent_reference": {
        "decision": "downgrade_to_adjacent_product_fit",
        "scope": "current_subsector_adjacent_reference",
        "review_status": "manual_validated_adjacent_reference",
        "fit_status": "adjacent",
        "severity": "minor",
        "corrected_code": SUBSECTOR_CODE,
        "corrected_label": SUBSECTOR_LABEL,
    },
    "keep_broad_reference": {
        "decision": "downgrade_to_adjacent_product_fit",
        "scope": "current_subsector_adjacent_reference",
        "review_status": "manual_validated_adjacent_reference",
        "fit_status": "broad_reference",
        "severity": "minor",
        "corrected_code": SUBSECTOR_CODE,
        "corrected_label": SUBSECTOR_LABEL,
    },
    "exclude_from_scope": {
        "decision": "reclassify_out_of_current_subsector",
        "scope": "reclassify_out_of_current_subsector",
        "review_status": "manual_correction_required",
        "fit_status": "exclude",
        "severity": "major",
        "corrected_code": "OUT_OF_SCOPE",
        "corrected_label": "Out of Current Computer Services Scope",
    },
}


def import_scope_followup_review(source_file: Path = DEFAULT_SOURCE_FILE) -> dict[str, Any]:
    """Import analyst-completed follow-up review and merge it into current registries."""
    source_file = source_file.expanduser().resolve()
    rows = load_csv(source_file)
    project_source_copy = source_copy_path(source_file, COMPUTER_SERVICES_DIR / "inputs")
    review_source_copy = source_copy_path(source_file, COMPUTER_SERVICES_DIR / "review")
    project_source_copy.parent.mkdir(parents=True, exist_ok=True)
    review_source_copy.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source_file, project_source_copy)
    shutil.copyfile(source_file, review_source_copy)

    company_names = load_company_names()
    manual_accuracy_records = [manual_accuracy_record(row, company_names, source_file) for row in rows]
    manual_accuracy_records = [record for record in manual_accuracy_records if record.get("ticker")]
    merged_accuracy = merge_records(
        load_existing_records(MANUAL_ACCURACY_JSON),
        manual_accuracy_records,
        key_fields=("ticker", "source_subsector_code"),
    )
    write_manual_accuracy_registry(merged_accuracy, source_file)

    revenue_product_records = [revenue_product_override_record(row, source_file) for row in rows]
    revenue_product_records = [record for record in revenue_product_records if record.get("ticker")]
    merged_revenue_product = merge_records(
        load_existing_records(REVENUE_PRODUCT_OVERRIDE_JSON),
        revenue_product_records,
        key_fields=("ticker",),
    )
    write_revenue_product_overrides(merged_revenue_product, source_file)

    revenue_top3_records = [manual_revenue_top3_record(row, source_file) for row in rows]
    revenue_top3_records = [record for record in revenue_top3_records if record.get("ticker")]
    merged_revenue_top3 = merge_records(
        load_existing_records(MANUAL_REVENUE_TOP3_JSON),
        revenue_top3_records,
        key_fields=("ticker", "active_subsector_code"),
    )
    write_manual_revenue_top3(merged_revenue_top3, source_file)

    product_review_records = [manual_product_review_record(row, company_names, source_file) for row in rows]
    product_review_records = [record for record in product_review_records if record.get("ticker")]
    merged_product_reviews = merge_records(
        load_existing_records(MANUAL_PRODUCT_REVIEW_JSON),
        product_review_records,
        key_fields=("ticker", "source_subsector_code"),
    )
    write_manual_product_reviews(merged_product_reviews, source_file)

    unresolved_rows = [
        row
        for row in rows
        if clean_code(row.get("reviewer_final_decision")) not in DECISION_POLICY
        or clean_code(row.get("reviewer_completion_status")) not in {"completed_no_remaining_blanks", "reviewed_confirmed"}
    ]
    unresolved_csv = unresolved_path_for_source(source_file)
    write_csv(unresolved_csv, unresolved_rows, rows[0].keys() if rows else [])

    summary = {
        "import_id": import_id_for_source(source_file),
        "status": "generated",
        "source_file": str(source_file),
        "copied_to": [str(project_source_copy), str(review_source_copy)],
        "source_row_count": len(rows),
        "followup_decision_counts": dict(Counter(clean_code(row.get("reviewer_final_decision")) for row in rows)),
        "followup_fit_counts": dict(Counter(clean_code(row.get("reviewer_corrected_fit_status")) for row in rows)),
        "followup_active_display_counts": dict(Counter(clean_code(row.get("reviewer_keep_in_active_display")) for row in rows)),
        "followup_revenue_status_counts": dict(Counter(clean_code(row.get("reviewer_revenue_source_status")) for row in rows)),
        "manual_accuracy_records_replaced_or_added": len(manual_accuracy_records),
        "manual_accuracy_registry_records": len(merged_accuracy),
        "manual_accuracy_registry_scope_counts": dict(Counter(record.get("manual_effective_scope_status", "") for record in merged_accuracy)),
        "revenue_product_overrides_replaced_or_added": len(revenue_product_records),
        "revenue_product_override_records": len(merged_revenue_product),
        "manual_revenue_top3_replaced_or_added": len(revenue_top3_records),
        "manual_revenue_top3_records": len(merged_revenue_top3),
        "manual_product_review_replaced_or_added": len(product_review_records),
        "manual_product_review_records": len(merged_product_reviews),
        "unresolved_after_import": len(unresolved_rows),
        "outputs": {
            "manual_accuracy_json": str(MANUAL_ACCURACY_JSON.relative_to(BASE_DIR)),
            "revenue_product_manual_overrides": str(REVENUE_PRODUCT_OVERRIDE_JSON.relative_to(BASE_DIR)),
            "manual_revenue_top3": str(MANUAL_REVENUE_TOP3_JSON.relative_to(BASE_DIR)),
            "manual_product_review_overrides": str(MANUAL_PRODUCT_REVIEW_JSON.relative_to(BASE_DIR)),
            "post_import_unresolved": str(unresolved_csv.relative_to(BASE_DIR)),
        },
    }
    write_json(import_summary_path_for_source(source_file), summary)
    return summary


def manual_accuracy_record(row: dict[str, str], company_names: dict[str, str], source_file: Path) -> dict[str, str]:
    """Convert one follow-up review row to the shared manual accuracy schema."""
    ticker = clean_ticker(row.get("ticker"))
    decision_key = clean_code(row.get("reviewer_final_decision"))
    policy = DECISION_POLICY.get(decision_key, fallback_policy(row))
    company_name = company_names.get(ticker, clean(row.get("company_name")))
    evidence_summary = compact_join([row.get("manual_evidence_summary"), row.get("reviewer_notes")])
    issue_note = compact_join([row.get("manual_issue_note"), row.get("qa_flags"), row.get("smart_review_reasons")])
    action_note = compact_join(
        [
            row.get("reviewer_recommended_corrective_action"),
            f"business_lane={clean(row.get('reviewer_business_lane'))}",
            f"comparable_tier={clean(row.get('reviewer_comparable_tier'))}",
            f"revenue_source_status={clean(row.get('reviewer_revenue_source_status'))}",
            f"numeric_use={clean(row.get('reviewer_numeric_use_in_model'))}",
        ]
    )
    source_ref_notes = compact_join(
        [
            f"source_file={source_file}",
            f"review_bucket={clean(row.get('review_bucket'))}",
            f"review_priority_hint={clean(row.get('review_priority_hint'))}",
            f"reviewer_completion_status={clean(row.get('reviewer_completion_status'))}",
            f"reviewer_pairwise_peer_rule={clean(row.get('reviewer_pairwise_peer_rule'))}",
            f"reviewer_completed_at={clean(row.get('reviewer_completed_at'))}",
        ]
    )
    source_urls = " | ".join(dedupe_text([row.get("reviewer_source_url"), row.get("manual_accuracy_source_urls")]))
    return {
        "ticker": ticker,
        "company_name": company_name,
        "source_subsector_code": SUBSECTOR_CODE,
        "source_subsector_label": SUBSECTOR_LABEL,
        "source_smart_review_priority": clean(row.get("smart_review_priority") or row.get("review_priority_hint")),
        "source_pipeline_consistency_score": clean(row.get("quality_score")),
        "manual_accuracy_review_status": policy["review_status"],
        "manual_accuracy_decision": policy["decision"],
        "manual_effective_scope_status": policy["scope"],
        "corrected_subsector_code": policy["corrected_code"],
        "corrected_subsector_label": policy["corrected_label"],
        "corrected_fit_status": policy["fit_status"],
        "manual_confidence": clean(row.get("reviewer_confidence") or row.get("reviewer_source_confidence") or row.get("manual_accuracy_confidence")),
        "review_severity": policy["severity"],
        "manual_evidence_summary": evidence_summary,
        "manual_issue_note": issue_note,
        "recommended_corrective_action_manual": action_note,
        "source_urls": source_urls,
        "source_ref_notes": source_ref_notes,
        "second_pass_review_status": review_stage_label(source_file),
        "second_pass_change_type": policy["decision"],
        "second_pass_audit_note": action_note,
        "second_pass_reviewer_confidence": clean(row.get("reviewer_confidence") or row.get("reviewer_source_confidence")),
        "second_pass_needs_followup": "no",
        "third_pass_audit_verdict": "reviewed",
        "third_pass_change_type": policy["decision"],
        "third_pass_final_decision": policy["decision"],
        "third_pass_final_subsector_code": policy["corrected_code"],
        "third_pass_final_subsector_label": policy["corrected_label"],
        "third_pass_final_fit_status": policy["fit_status"],
        "third_pass_audit_note": action_note,
        "third_pass_confidence": clean(row.get("reviewer_confidence") or row.get("reviewer_source_confidence")),
        "third_pass_needs_followup": "no",
        "third_pass_reviewed_at": date.today().isoformat(),
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
    }


def fallback_policy(row: dict[str, str]) -> dict[str, str]:
    """Return conservative policy for an unrecognized follow-up decision."""
    status = clean_code(row.get("reviewer_corrected_fit_status"))
    if status in {"core_computer_services", "core_subsector"}:
        return DECISION_POLICY["confirmed_keep_core"]
    if status in {"partial_computer_services", "partial_product_fit"}:
        return DECISION_POLICY["keep_partial_peer"]
    if status in {"adjacent_ecosystem", "adjacent_product_fit"}:
        return DECISION_POLICY["keep_adjacent_reference"]
    if status == "broad_reference":
        return DECISION_POLICY["keep_broad_reference"]
    if status == "reject_not_computer_services":
        return DECISION_POLICY["exclude_from_scope"]
    return {
        "decision": "needs_more_research",
        "scope": "manual_scope_unclear",
        "review_status": "manual_followup_recommended",
        "fit_status": "needs_more_research",
        "severity": "major",
        "corrected_code": SUBSECTOR_CODE,
        "corrected_label": SUBSECTOR_LABEL,
    }


def revenue_product_override_record(row: dict[str, str], source_file: Path) -> dict[str, Any]:
    """Build one detailed revenue/product override record for the map layer."""
    ticker = clean_ticker(row.get("ticker"))
    decision = clean_code(row.get("reviewer_final_decision"))
    map_decision = "reject" if decision == "exclude_from_scope" else "replace"
    return {
        "ticker": ticker,
        "company_name": clean(row.get("company_name")),
        "manual_decision": map_decision,
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
        "notes": compact_join([row.get("reviewer_notes"), row.get("manual_evidence_summary")]),
        "source_urls": " | ".join(dedupe_text([row.get("reviewer_source_url"), row.get("manual_accuracy_source_urls")])),
        "verification_status": clean(row.get("reviewer_completion_status")),
        "manual_confidence": clean(row.get("reviewer_confidence") or row.get("reviewer_source_confidence")),
        "qa_action": clean(row.get("reviewer_final_decision")),
        "manual_anchor_fit_status": clean(row.get("reviewer_corrected_fit_status")),
        "revenue_source_status": clean(row.get("reviewer_revenue_source_status")),
        "numeric_use_in_model": clean(row.get("reviewer_numeric_use_in_model")),
        "top_revenue_sources": followup_sources_for_row(row, source_file),
    }


def followup_sources_for_row(row: dict[str, str], source_file: Path) -> list[dict[str, Any]]:
    """Normalize reviewer-corrected top revenue sources."""
    sources = []
    source_url = first_url(row.get("reviewer_source_url") or row.get("manual_accuracy_source_urls"))
    evidence_text = compact_join(
        [
            row.get("reviewer_notes"),
            row.get("manual_evidence_summary"),
            row.get("reviewer_business_lane"),
            row.get("reviewer_revenue_source_status"),
        ]
    )
    for index in range(1, 4):
        name = clean(row.get(f"reviewer_corrected_source_{index}_name") or row.get(f"source_{index}_name"))
        metric = source_metric_display(row, index)
        if not name and not metric:
            continue
        parsed = parse_revenue_metric(metric)
        products = source_products(row, index, name, evidence_text)
        evidence = {
            "source_id": "manual_computer_services_scope_followup_review",
            "local_text_path": str(source_file),
            "source_url": source_url,
            "evidence_role": "manual_scope_followup_revenue_product_review",
            "snippet": evidence_text or metric,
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
                "revenue_source_status": clean(row.get("reviewer_revenue_source_status")),
                "numeric_use_in_model": clean(row.get("reviewer_numeric_use_in_model")),
                "extraction_method": "manual_scope_followup_revenue_source_override",
                "confidence": clean(row.get("reviewer_confidence") or row.get("reviewer_source_confidence")) or "manual_reviewed",
                "important_products": products,
                "important_product_records": [
                    product_record(row, product, name, evidence_text, evidence)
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
    evidence_text: str,
    evidence: dict[str, str],
) -> dict[str, Any]:
    """Build one source-backed manual product record."""
    return {
        "product_id": stable_id(row.get("ticker", ""), source_name, product),
        "product_name": product,
        "product_description": description_for_product(row, product, source_name, evidence_text),
        "matched_terms": [product],
        "evidence": [evidence],
    }


def description_for_product(row: dict[str, str], product: str, source_name: str, evidence_text: str) -> str:
    """Return a compact description from reviewer text and source-level product descriptions."""
    explicit_descriptions = split_values(row.get("product_entity_one_sentence_descriptions"))
    explicit_descriptions.extend(split_values(row.get("source_1_product_descriptions")))
    explicit_descriptions.extend(split_values(row.get("source_2_product_descriptions")))
    explicit_descriptions.extend(split_values(row.get("source_3_product_descriptions")))
    for description in explicit_descriptions:
        if product.lower() in description.lower() or len(explicit_descriptions) == 1:
            return trim_sentence(description, 280)
    business_lane = clean(row.get("reviewer_business_lane"))
    return trim_sentence(
        f"{product} is tied to {source_name or 'the reviewed Computer Services revenue source'} for {clean(row.get('company_name'))}. {business_lane}",
        280,
    )


def manual_revenue_top3_record(row: dict[str, str], source_file: Path) -> dict[str, str]:
    """Build final CSV top-3 override from follow-up review."""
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
        "gap_priority": clean(row.get("review_priority_hint") or row.get("smart_review_priority")),
        "gap_reasons": clean(row.get("review_queue_flags") or row.get("smart_review_reasons")),
        "existing_revenue_granularity": clean(row.get("revenue_context_status") or row.get("review_bucket")),
        "manual_revenue_granularity": classify_followup_revenue_granularity(row),
        "manual_source_1_revenue": source_metric_display(row, 1),
        "manual_source_2_revenue": source_metric_display(row, 2),
        "manual_source_3_revenue": source_metric_display(row, 3),
        "manual_source_urls": " | ".join(dedupe_text([row.get("reviewer_source_url"), row.get("manual_accuracy_source_urls")])),
        "manual_notes": compact_join([row.get("reviewer_notes"), row.get("reviewer_revenue_source_status"), row.get("reviewer_numeric_use_in_model")]),
        "top_revenue_sources": " ; ".join(f"#{index + 1} {name}" for index, name in enumerate(source_names)),
        "llm_revenue_reasoning_result_status": "",
        "llm_revenue_reasoning_result_confidence": "",
        "llm_revenue_reasoning_result_summary": "",
        "llm_revenue_reasoning_result_flags": "",
        "manual_revenue_override_status": "manual_scope_followup_revenue_top3_review_applied",
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
    }


def classify_followup_revenue_granularity(row: dict[str, str]) -> str:
    """Classify reviewer-corrected revenue source quality."""
    status = clean_code(row.get("reviewer_revenue_source_status"))
    if status == "do_not_use_numeric":
        return "manual_reviewed_do_not_use_numeric"
    if status == "replace_extracted_sources":
        return "manual_reviewer_replaced_top3_sources"
    if status == "usable_with_caution":
        return "manual_reviewed_use_with_caution"
    names = " ".join(row.get(f"reviewer_corrected_source_{index}_name", "") for index in range(1, 4)).lower()
    if any(term in names for term in ["segment", "business", "division", "operations"]):
        return "segment_or_business_line"
    if any(term in names for term in ["product", "service", "platform", "cloud", "processing", "hosting", "consulting"]):
        return "product_or_service_line"
    return "mixed_product_and_business_line"


def manual_product_review_record(
    row: dict[str, str],
    company_names: dict[str, str],
    source_file: Path,
) -> dict[str, str]:
    """Build product/entity additions from follow-up review fields."""
    ticker = clean_ticker(row.get("ticker"))
    additions = []
    additions.extend(split_values(row.get("reviewer_business_lane")))
    for index in range(1, 4):
        additions.append(clean(row.get(f"reviewer_corrected_source_{index}_name") or row.get(f"source_{index}_name")))
    additions = clean_product_entities(additions)
    return {
        "ticker": ticker,
        "company_name": company_names.get(ticker, clean(row.get("company_name"))),
        "source_subsector_code": SUBSECTOR_CODE,
        "source_subsector_label": SUBSECTOR_LABEL,
        "manual_product_entity_additions": " | ".join(dedupe_text(additions)[:18]),
        "manual_product_entity_removals": "",
        "manual_source_urls": " | ".join(dedupe_text([row.get("reviewer_source_url"), row.get("manual_accuracy_source_urls")])),
        "manual_reviewer_notes": compact_join([row.get("reviewer_notes"), row.get("manual_evidence_summary")]),
        "manual_revenue_source_override": " | ".join(
            dedupe_text(row.get(f"reviewer_corrected_source_{index}_name") for index in range(1, 4))
        ),
        "manual_comparable_notes": compact_join(
            [
                row.get("reviewer_comparable_tier"),
                row.get("reviewer_pairwise_peer_rule"),
                row.get("reviewer_corrected_fit_status"),
            ]
        ),
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
    }


def source_products(row: dict[str, str], index: int, source_name: str, evidence_text: str) -> list[str]:
    """Return product/service names associated with one revenue source."""
    candidates = []
    # Reviewer notes are evidence, not product candidates. Use corrected source names and business lane only.
    candidates.extend(manual_products(source_name, "", row.get("reviewer_business_lane", "")))
    return clean_product_entities(candidates)[:8]


def source_metric_display(row: dict[str, str], index: int) -> str:
    """Build a readable source metric string without inventing missing numeric values."""
    status = clean_code(row.get("reviewer_revenue_source_status"))
    if "do_not_use" in status:
        return f"Reviewer marked numeric source as {clean(row.get('reviewer_revenue_source_status'))}."
    corrected_metric = clean(row.get(f"reviewer_corrected_source_{index}_revenue_or_metric"))
    if corrected_metric:
        return corrected_metric
    amount = clean(row.get(f"source_{index}_revenue"))
    percent = clean(row.get(f"source_{index}_percent"))
    pieces = []
    if amount:
        pieces.append(amount)
    if percent:
        pieces.append(f"percent={percent}")
    return " ; ".join(pieces)


def split_values(value: Any) -> list[str]:
    """Split semicolon, pipe, slash, and comma-delimited human review cells."""
    raw = clean(value)
    if not raw:
        return []
    parts = re.split(r"\s*\|\s*|\s*;\s*|,(?=\s*[A-Z0-9])", raw)
    return [part.strip(" -:/") for part in parts if part.strip(" -:/")]


def clean_product_entities(values: list[Any]) -> list[str]:
    """Normalize and filter product/entity candidates from manual and prior machine fields."""
    cleaned = []
    for value in values:
        entity = clean_product_entity(value)
        if not entity or is_low_value_product_entity(entity):
            continue
        cleaned.append(entity)
    return dedupe_text(cleaned)


def clean_product_entity(value: Any) -> str:
    """Remove inherited display suffixes and non-product scaffolding from entity text."""
    text = clean(value)
    text = re.sub(r"\s+Computer Services General Review offerings\b", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\bunmapped\s*/\s*needs verification\b", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\bmanual reviewed revenue context\b", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+as_reported\b", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+revenue$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text).strip(" -:/")
    return text


def is_low_value_product_entity(value: Any) -> bool:
    """Filter noisy tokens that should not become product entities."""
    text = clean(value)
    lowered = text.lower()
    if len(text) < 3:
        return True
    if re.fullmatch(r"\d{4}", lowered):
        return True
    if lowered in {"other", "revenue", "services", "products", "platform", "not disclosed", "reportable segment"}:
        return True
    if lowered.startswith(("other/", "other ", "percent=", "reviewer marked")):
        return True
    if re.search(
        r"related party|due to customer|customer deposits?|additional customer funding|"
        r"current portion|non-current portion|lease[- ]related|"
        r"deferred tax|common stock|preferred stock|warrant|shareholder|stockholder|"
        r"operating lease|finance lease|liabilit|maturit|debt|interest expense|interest income|"
        r"technology and development|sales and marketing|general and administrative|"
        r"cost of revenue|operating income|net income|cash flow|"
        r"transferred over time|transferred at a point in time|not computer services|not a computer service|"
        r"not in computer services|not core computer services|"
        r"keep as|do not treat|do not use|machine source|machine output|machine product|"
        r"source_[123]|source [123]|kpi,? not|not revenue|not a reportable|"
        r"replace_extracted_sources|replace_old_values|usable_after_normalization|usable_with_caution|"
        r"geographic revenue only|customer concentration|single-segment|single segment|"
        r"spend volume|bitcoin earned|redemption of cryptocurrency|future contracts?|fast-moving consumer goods|fmcg|"
        r"distributions from equity method investments|technology and infrastructure|"
        r"non-service revenue|interest on funds|not independent product source|strategic-customer revenue|"
        r"revenue type disaggregation|not a peer lane|separate from service revenue|"
        r"\b(?:rmb|usd|eur|gbp)\s?\d+(?:\.\d+)?\b|"
        r"original \$|2025 disclosure|filing says|total revenue was",
        lowered,
    ):
        return True
    return False


def write_manual_accuracy_registry(records: list[dict[str, str]], source_file: Path) -> None:
    """Write local and sector-level manual accuracy registries."""
    payload = {
        "registry_id": "computer_services_manual_accuracy_review_registry_v1",
        "status": "generated_with_scope_followup_review",
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "record_count": len(records),
        "decision_counts": dict(Counter(record.get("manual_accuracy_decision", "") for record in records)),
        "review_status_counts": dict(Counter(record.get("manual_accuracy_review_status", "") for record in records)),
        "effective_scope_counts": dict(Counter(record.get("manual_effective_scope_status", "") for record in records)),
        "records": records,
    }
    write_json(MANUAL_ACCURACY_JSON, payload)
    write_json(SECTOR_MANUAL_ACCURACY_JSON, payload)
    write_csv(MANUAL_ACCURACY_CSV, records, MANUAL_ACCURACY_FIELDS)
    write_csv(SECTOR_MANUAL_ACCURACY_CSV, records, MANUAL_ACCURACY_FIELDS)


def write_revenue_product_overrides(records: list[dict[str, Any]], source_file: Path) -> None:
    """Write detailed revenue/product overrides."""
    write_json(
        REVENUE_PRODUCT_OVERRIDE_JSON,
        {
            "override_id": "computer_services_revenue_product_manual_overrides_v1",
            "status": "generated_with_scope_followup_review",
            "source_file": str(source_file),
            "generated_at": date.today().isoformat(),
            "record_count": len(records),
            "records": records,
        },
    )


def write_manual_revenue_top3(records: list[dict[str, str]], source_file: Path) -> None:
    """Write final-CSV manual top-3 revenue source overrides."""
    payload = {
        "override_id": "computer_services_manual_revenue_top3_overrides_v1",
        "status": "generated_with_scope_followup_review",
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "record_count": len(records),
        "granularity_counts": dict(Counter(record.get("manual_revenue_granularity", "") for record in records)),
        "records": records,
    }
    write_json(MANUAL_REVENUE_TOP3_JSON, payload)
    write_json(SECTOR_MANUAL_REVENUE_TOP3_JSON, payload)
    write_csv(MANUAL_REVENUE_TOP3_CSV, records, REVENUE_OVERRIDE_FIELDS)
    write_csv(SECTOR_MANUAL_REVENUE_TOP3_CSV, records, REVENUE_OVERRIDE_FIELDS)


def write_manual_product_reviews(records: list[dict[str, str]], source_file: Path) -> None:
    """Write product/entity manual additions."""
    payload = {
        "override_id": "computer_services_manual_product_review_overrides_v1",
        "status": "generated_with_scope_followup_review",
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "record_count": len(records),
        "records": records,
    }
    fields = sorted({key for record in records for key in record})
    write_json(MANUAL_PRODUCT_REVIEW_JSON, payload)
    write_json(SECTOR_MANUAL_PRODUCT_REVIEW_JSON, payload)
    write_csv(MANUAL_PRODUCT_REVIEW_CSV, records, fields)
    write_csv(SECTOR_MANUAL_PRODUCT_REVIEW_CSV, records, fields)


def load_existing_records(path: Path) -> list[dict[str, Any]]:
    """Load records from an existing registry, if present."""
    if not path.exists():
        return []
    return list(load_json(path).get("records", []))


def merge_records(
    existing: list[dict[str, Any]],
    updates: list[dict[str, Any]],
    *,
    key_fields: tuple[str, ...],
) -> list[dict[str, Any]]:
    """Merge records, replacing existing rows with new follow-up updates."""
    update_by_key = {record_key(record, key_fields): record for record in updates if record_key(record, key_fields)}
    merged = [record for record in existing if record_key(record, key_fields) not in update_by_key]
    merged.extend(update_by_key.values())
    return sorted(merged, key=lambda record: tuple(str(record.get(field, "")) for field in key_fields))


def record_key(record: dict[str, Any], key_fields: tuple[str, ...]) -> tuple[str, ...]:
    """Build a normalized key from a record."""
    values = []
    for field in key_fields:
        value = clean(record.get(field))
        if field == "ticker":
            value = value.upper()
        values.append(value)
    if not all(values):
        return tuple()
    return tuple(values)


def load_csv(path: Path) -> list[dict[str, str]]:
    """Load CSV rows and retain source row numbers."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = []
        for index, row in enumerate(csv.DictReader(handle), start=2):
            row["_source_row_num"] = str(index)
            rows.append(row)
        return rows


def source_copy_path(source_file: Path, directory: Path) -> Path:
    """Return a source-copy path that preserves each manual review artifact."""
    if source_file.name:
        return directory / source_file.name
    return PROJECT_SOURCE_COPY if directory.name == "inputs" else REVIEW_SOURCE_COPY


def import_summary_path_for_source(source_file: Path) -> Path:
    """Return import summary path for a specific manual review file."""
    if "machine_classified_confirmation" in source_file.name:
        return COMPUTER_SERVICES_DIR / "review" / "computer_services_machine_classified_confirmation_import_summary.json"
    return FOLLOWUP_IMPORT_SUMMARY_JSON


def unresolved_path_for_source(source_file: Path) -> Path:
    """Return unresolved queue path for a specific manual review file."""
    if "machine_classified_confirmation" in source_file.name:
        return COMPUTER_SERVICES_DIR / "review" / "computer_services_machine_classified_confirmation_post_import_unresolved.csv"
    return FOLLOWUP_UNRESOLVED_CSV


def import_id_for_source(source_file: Path) -> str:
    """Return import id for a specific source file."""
    if "machine_classified_confirmation" in source_file.name:
        return "computer_services_machine_classified_confirmation_review_import_v1"
    return "computer_services_scope_followup_review_import_v1"


def review_stage_label(source_file: Path) -> str:
    """Return stage label written into manual accuracy records."""
    if "machine_classified_confirmation" in source_file.name:
        return "computer_services_machine_classified_confirmation_review_completed"
    return "computer_services_scope_followup_review_completed"


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_file", nargs="?", type=Path, default=DEFAULT_SOURCE_FILE)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = import_scope_followup_review(args.source_file)
    print("Computer Services scope follow-up review imported.")
    print("Source rows:", summary["source_row_count"])
    print("Manual accuracy registry records:", summary["manual_accuracy_registry_records"])
    print("Manual scope counts:", summary["manual_accuracy_registry_scope_counts"])
    print("Revenue product overrides:", summary["revenue_product_override_records"])
    print("Manual revenue top-3 overrides:", summary["manual_revenue_top3_records"])
    print("Unresolved after import:", summary["unresolved_after_import"])


if __name__ == "__main__":
    main()
