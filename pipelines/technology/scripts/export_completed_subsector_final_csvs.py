"""Export final company-level CSVs for completed Technology Hardware subsectors."""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from icb_technology_taxonomy import BASE_DIR
from import_completed_subsector_manual_accuracy_review import (
    load_manual_accuracy_index,
    manual_record_for_subsector,
)

SECTOR_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
)
MANUAL_REVENUE_OVERRIDE_PATH = SECTOR_DIR / "outputs" / "manual_revenue_top3_overrides.json"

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

FINAL_FIELDS = [
    "subsector_code",
    "subsector_label",
    "company_id",
    "ticker",
    "company_name",
    "rank",
    "market_cap_usd_approx",
    "comparison_scope",
    "icb_sector_code",
    "icb_sector_label",
    "icb_subsector_code",
    "icb_subsector_label",
    "manual_accuracy_review_status",
    "manual_accuracy_decision",
    "manual_effective_scope_status",
    "manual_corrected_subsector_code",
    "manual_corrected_subsector_label",
    "manual_corrected_fit_status",
    "manual_accuracy_confidence",
    "manual_review_severity",
    "manual_evidence_summary",
    "manual_issue_note",
    "manual_recommended_corrective_action",
    "manual_accuracy_source_urls",
    "manual_source_ref_notes",
    "second_pass_review_status",
    "second_pass_change_type",
    "second_pass_audit_note",
    "second_pass_reviewer_confidence",
    "second_pass_needs_followup",
    "third_pass_audit_verdict",
    "third_pass_change_type",
    "third_pass_final_decision",
    "third_pass_final_subsector_code",
    "third_pass_final_subsector_label",
    "third_pass_final_fit_status",
    "third_pass_audit_note",
    "third_pass_confidence",
    "third_pass_needs_followup",
    "third_pass_reviewed_at",
    "effective_subsector_code",
    "effective_subsector_label",
    "effective_fit_status",
    "effective_scope_status",
    "effective_recommended_action",
    "product_lane",
    "product_lane_label",
    "product_name",
    "product_description",
    "named_product_count",
    "named_products",
    "named_product_granularity_summary",
    "named_product_coverage_status",
    "named_product_source_types",
    "named_product_evidence_paths",
    "named_product_review_flags",
    "product_entity_count",
    "specific_product_entity_count",
    "model_or_sku_entity_count",
    "product_entities",
    "product_entity_descriptions",
    "product_entity_one_sentence_descriptions",
    "product_entity_description_quality",
    "product_entity_description_cleaning_flags",
    "product_entity_model_or_sku_names",
    "product_entity_named_product_or_platform_names",
    "product_entity_family_names",
    "product_entity_granularity_summary",
    "product_entity_source_types",
    "product_entity_source_trace_summary",
    "product_entity_description_source_summary",
    "product_entity_evidence_path_count",
    "product_entity_source_url_count",
    "product_entity_description_trace_coverage_rate",
    "product_entity_cleaning_class_summary",
    "product_entity_cleaning_decision_summary",
    "product_entity_cleaning_methods",
    "product_entity_review_flags",
    "product_entity_source_trace_review_flags",
    "product_comparable_row_count",
    "product_comparable_anchor_product_count",
    "product_comparable_valid_peer_product_count",
    "product_comparable_valid_peer_product_rate",
    "product_comparable_top_matches",
    "product_comparable_relationship_tier_summary",
    "product_comparable_reasoning_decision_summary",
    "product_comparable_reasoning_methods",
    "product_comparable_external_reference_tickers",
    "product_comparable_review_flags",
    "product_entity_comparable_row_count",
    "product_entity_comparable_anchor_entity_count",
    "product_entity_comparable_valid_peer_entity_count",
    "product_entity_comparable_valid_peer_entity_rate",
    "product_entity_comparable_strong_peer_count",
    "product_entity_comparable_top_matches",
    "product_entity_comparable_relationship_tier_summary",
    "product_entity_comparable_reasoning_decision_summary",
    "product_entity_comparable_company_signal_sources",
    "product_entity_comparable_review_flags",
    "technology_tags",
    "deployment_context",
    "customer_use_cases",
    "source_backed_status",
    "annual_filing_form_type",
    "annual_filing_date",
    "annual_filing_source_id",
    "sec_cik",
    "sec_sic",
    "sec_sic_description",
    "revenue_context_status",
    "manual_override_status",
    "manual_decision",
    "manual_revenue_override_status",
    "manual_revenue_override_granularity",
    "manual_revenue_override_source_urls",
    "manual_revenue_override_notes",
    "manual_fourth_audit_status",
    "manual_fourth_audit_review_decision",
    "manual_fourth_audit_risk_tier",
    "manual_fourth_audit_issue_flags",
    "manual_fourth_audit_core_peer_eligible",
    "manual_fourth_audit_broad_scope",
    "manual_fourth_audit_needs_numeric_followup",
    "manual_fourth_audit_source_url",
    "manual_fourth_audit_recommendation",
    "filing_reasoning_coverage_status",
    "filing_reasoning_coverage_method",
    "revenue_source_count",
    "top_revenue_sources",
    "source_1_name",
    "source_1_revenue",
    "source_1_percent",
    "source_1_percent_raw",
    "source_1_percent_calculated",
    "source_1_percent_source",
    "source_1_products",
    "source_1_product_descriptions",
    "source_1_extraction_method",
    "source_1_confidence",
    "source_1_evidence_paths",
    "source_1_evidence_snippets",
    "source_2_name",
    "source_2_revenue",
    "source_2_percent",
    "source_2_percent_raw",
    "source_2_percent_calculated",
    "source_2_percent_source",
    "source_2_products",
    "source_2_product_descriptions",
    "source_2_extraction_method",
    "source_2_confidence",
    "source_2_evidence_paths",
    "source_2_evidence_snippets",
    "source_3_name",
    "source_3_revenue",
    "source_3_percent",
    "source_3_percent_raw",
    "source_3_percent_calculated",
    "source_3_percent_source",
    "source_3_products",
    "source_3_product_descriptions",
    "source_3_extraction_method",
    "source_3_confidence",
    "source_3_evidence_paths",
    "source_3_evidence_snippets",
    "revenue_disclosure_level",
    "sku_revenue_disclosure_status",
    "revenue_disclosure_note",
    "quality_score",
    "subsector_fit_status",
    "revenue_granularity",
    "product_detail_level",
    "business_change_risk",
    "llm_reasoning_priority",
    "llm_revenue_reasoning_packet_count",
    "llm_revenue_reasoning_packet_priority",
    "llm_revenue_reasoning_top_questions",
    "llm_revenue_reasoning_result_status",
    "llm_revenue_reasoning_result_confidence",
    "llm_revenue_reasoning_result_summary",
    "llm_revenue_reasoning_result_flags",
    "quality_review_priority",
    "pipeline_consistency_score",
    "smart_review_priority",
    "smart_review_reasons",
    "smart_review_queue_rank",
    "qa_flags",
    "recommended_next_action",
    "nlp_candidate_count",
    "nlp_candidate_count_as_anchor",
    "nlp_candidate_count_as_peer",
    "nlp_human_judged_candidate_count",
    "nlp_existing_rule_overlap_count",
    "nlp_new_candidate_count",
    "nlp_review_required_count",
    "nlp_top_candidates",
    "nlp_core_peer_tickers",
    "nlp_partial_peer_tickers",
    "nlp_adjacent_ecosystem_tickers",
    "nlp_broad_reference_tickers",
    "nlp_reject_tickers",
    "human_validated_pair_count",
    "human_core_peer_tickers",
    "human_partial_peer_tickers",
    "human_adjacent_ecosystem_tickers",
    "human_broad_reference_tickers",
    "human_reject_tickers",
    "human_top_peer_notes",
    "review_queue_flags",
]

PEER_TIER_ORDER = {
    "core_peer": 1,
    "partial_peer": 2,
    "adjacent_ecosystem": 3,
    "broad_reference": 4,
    "reject": 5,
}

PRODUCT_READINESS_REVIEW_FIELDS = [
    "subsector_code",
    "subsector_label",
    "ticker",
    "company_name",
    "effective_scope_status",
    "effective_fit_status",
    "revenue_granularity",
    "product_detail_level",
    "revenue_disclosure_level",
    "sku_revenue_disclosure_status",
    "revenue_disclosure_note",
    "product_entity_description_quality",
    "product_entity_description_cleaning_flags",
    "product_entity_one_sentence_descriptions",
    "product_entity_source_trace_review_flags",
    "recommended_next_action",
    "qa_flags",
]


def export_final_csvs() -> dict[str, Any]:
    """Export one final CSV per completed subsector."""
    outputs = []
    readiness_rows = []
    for config in SUBSECTORS:
        rowset = build_subsector_rows(config)
        output_path = config["dir"] / "outputs" / config["final_csv_name"]
        write_csv(output_path, rowset, FINAL_FIELDS)
        write_product_readiness_review(config, rowset)
        readiness_rows.extend(product_readiness_review_rows(rowset))
        outputs.append(
            {
                "subsector_code": config["code"],
                "subsector_label": config["label"],
                "path": str(output_path.relative_to(BASE_DIR)),
                "row_count": len(rowset),
            }
        )
    write_csv(
        SECTOR_DIR / "outputs" / "completed_subsectors_product_readiness_review.csv",
        readiness_rows,
        PRODUCT_READINESS_REVIEW_FIELDS,
    )
    payload = {
        "export_id": "technology_hardware_completed_subsector_final_csvs_v1",
        "status": "generated",
        "exports": outputs,
    }
    write_json(SECTOR_DIR / "outputs" / "completed_subsector_final_csv_exports.json", payload)
    return payload


def write_product_readiness_review(config: dict[str, Any], rowset: list[dict[str, str]]) -> None:
    """Write a focused product-readiness review export for one subsector."""
    slug = config["final_csv_name"].replace("_final_all_data.csv", "")
    path = config["dir"] / "outputs" / f"{slug}_product_readiness_review.csv"
    write_csv(path, product_readiness_review_rows(rowset), PRODUCT_READINESS_REVIEW_FIELDS)


def product_readiness_review_rows(rowset: list[dict[str, str]]) -> list[dict[str, str]]:
    """Return rows with disclosure or description limitations worth tracking."""
    rows = []
    for row in rowset:
        if not needs_product_readiness_review(row):
            continue
        rows.append({field: row.get(field, "") for field in PRODUCT_READINESS_REVIEW_FIELDS})
    return rows


def needs_product_readiness_review(row: dict[str, str]) -> bool:
    """Return whether a row has disclosure or description polish risk."""
    return (
        row.get("sku_revenue_disclosure_status", "") != "sku_level_revenue_disclosed"
        or row.get("product_entity_description_quality", "") != "clean_one_sentence_descriptions_available"
        or bool(row.get("product_entity_description_cleaning_flags", ""))
    )


def build_subsector_rows(config: dict[str, Any]) -> list[dict[str, str]]:
    """Build final rows for one subsector."""
    base = config["dir"]
    full = load_json(base / "outputs" / "source_backed_full_pipeline.json")
    revenue_map = load_json(base / "outputs" / "revenue_product_map.json")
    quality = load_json(base / "outputs" / "revenue_product_quality_assessment.json")
    nlp_candidates = load_json(base / "outputs" / "nlp_comparable_candidates.json")
    named_layer_path = base / "outputs" / "named_product_layer.json"
    named_layer = load_json(named_layer_path) if named_layer_path.exists() else {"records": []}
    product_entity_path = base / "outputs" / "product_entity_layer.json"
    product_entity_layer = load_json(product_entity_path) if product_entity_path.exists() else {"records": []}
    product_comparable_path = SECTOR_DIR / "outputs" / "completed_subsectors_product_comparable_layer.json"
    product_comparable = load_json(product_comparable_path) if product_comparable_path.exists() else {"records": []}
    product_entity_comparable_path = SECTOR_DIR / "outputs" / "completed_subsectors_product_entity_comparable_layer.json"
    product_entity_comparable = load_json(product_entity_comparable_path) if product_entity_comparable_path.exists() else {"records": []}
    llm_packets_path = base / "outputs" / "llm_revenue_reasoning_packets.json"
    llm_packets = load_json(llm_packets_path) if llm_packets_path.exists() else {"packets": []}
    llm_results_path = base / "outputs" / "llm_revenue_reasoning_results.json"
    llm_results = load_json(llm_results_path) if llm_results_path.exists() else {"records": []}
    human_map_path = base / "outputs" / "human_validated_comparable_map.json"
    human_map = load_json(human_map_path) if human_map_path.exists() else {"company_index": {}}
    fourth_audit_path = base / "outputs" / "manual_fourth_audit_reasoning_overrides.json"
    fourth_audit = load_json(fourth_audit_path) if fourth_audit_path.exists() else {"records": []}

    products_by_company = {
        product["company_id"]: product
        for product in full.get("products", [])
    }
    revenue_by_ticker = {
        record["ticker"].upper(): record
        for record in revenue_map.get("company_records", [])
        if record.get("ticker")
    }
    quality_by_ticker = {
        record["ticker"].upper(): record
        for record in quality.get("assessments", [])
        if record.get("ticker")
    }
    named_by_ticker = build_named_product_summary_by_ticker(named_layer.get("records", []))
    product_entity_by_ticker = build_product_entity_summary_by_ticker(product_entity_layer.get("records", []))
    product_comparable_by_anchor = build_product_comparable_summary_by_anchor(product_comparable.get("records", []))
    product_entity_comparable_by_anchor = build_product_entity_comparable_summary_by_anchor(
        product_entity_comparable.get("records", [])
    )
    llm_revenue_by_ticker = build_llm_revenue_reasoning_summary_by_ticker(
        llm_packets.get("packets", []),
        llm_results.get("records", []),
    )
    manual_accuracy_by_ticker = load_manual_accuracy_index()
    manual_revenue_overrides = load_manual_revenue_override_index()
    fourth_audit_by_ticker = build_fourth_audit_index(fourth_audit.get("records", []))
    nlp_by_ticker = build_nlp_summary_by_ticker(nlp_candidates.get("candidate_records", []))
    human_by_ticker = build_human_summary_by_ticker(human_map.get("company_index", {}))
    review_flags_by_ticker = build_review_flags(base)

    rows = []
    for profile in sorted(full.get("company_profiles", []), key=profile_sort_key):
        ticker = profile["ticker"].upper()
        product = products_by_company.get(profile["company_id"], {})
        named_summary = named_by_ticker.get(ticker, empty_named_product_summary())
        product_entity_summary = product_entity_by_ticker.get(ticker, empty_product_entity_summary())
        manual_accuracy = manual_record_for_subsector(ticker, config["code"], manual_accuracy_by_ticker) or empty_manual_accuracy_summary()
        comparable_target_code = comparable_target_subsector_code(config["code"], manual_accuracy)
        revenue_override = (
            manual_revenue_overrides.get((ticker, config["code"]))
            or manual_revenue_overrides.get((ticker, comparable_target_code))
            or {}
        )
        revenue = apply_manual_revenue_override(revenue_by_ticker.get(ticker, {}), revenue_override)
        quality_record = apply_manual_revenue_quality(quality_by_ticker.get(ticker, {}), revenue_override)
        product_comparable_summary = product_comparable_by_anchor.get(
            (ticker, comparable_target_code),
            empty_product_comparable_summary(),
        )
        product_entity_comparable_summary = product_entity_comparable_by_anchor.get(
            (ticker, comparable_target_code),
            empty_product_entity_comparable_summary(),
        )
        llm_revenue_summary = llm_revenue_by_ticker.get(ticker, empty_llm_revenue_reasoning_summary())
        fourth_audit_record = fourth_audit_by_ticker.get(ticker, {})
        nlp_summary = nlp_by_ticker.get(ticker, empty_nlp_summary())
        human_summary = human_by_ticker.get(ticker, empty_human_summary())
        row = base_row(
            config,
            profile,
            product,
            revenue,
            quality_record,
            named_summary,
            product_entity_summary,
            product_comparable_summary,
            product_entity_comparable_summary,
            llm_revenue_summary,
            fourth_audit_record,
            manual_accuracy,
            revenue_override,
            nlp_summary,
            human_summary,
        )
        row["review_queue_flags"] = " | ".join(review_flags_by_ticker.get(ticker, []))
        rows.append(row)
    apply_smart_review_fields(rows)
    return rows


def base_row(
    config: dict[str, Any],
    profile: dict[str, Any],
    product: dict[str, Any],
    revenue: dict[str, Any],
    quality: dict[str, Any],
    named_summary: dict[str, Any],
    product_entity_summary: dict[str, Any],
    product_comparable_summary: dict[str, Any],
    product_entity_comparable_summary: dict[str, Any],
    llm_revenue_summary: dict[str, Any],
    fourth_audit: dict[str, Any],
    manual_accuracy: dict[str, Any],
    manual_revenue_override: dict[str, str],
    nlp_summary: dict[str, Any],
    human_summary: dict[str, Any],
) -> dict[str, str]:
    """Build one company-level final row."""
    effective_fields = effective_manual_fields(config, quality, manual_accuracy)
    row = {
        "subsector_code": config["code"],
        "subsector_label": config["label"],
        "company_id": profile.get("company_id", ""),
        "ticker": profile.get("ticker", ""),
        "company_name": profile.get("company_name", ""),
        "rank": str(profile.get("rank", "")),
        "market_cap_usd_approx": str(profile.get("market_cap_usd_approx", "") or ""),
        "comparison_scope": profile.get("comparison_scope", ""),
        "icb_sector_code": profile.get("icb_sector_code", ""),
        "icb_sector_label": profile.get("icb_sector_label", ""),
        "icb_subsector_code": profile.get("icb_subsector_code", ""),
        "icb_subsector_label": profile.get("icb_subsector_label", ""),
        "manual_accuracy_review_status": manual_accuracy.get("manual_accuracy_review_status", ""),
        "manual_accuracy_decision": manual_accuracy.get("manual_accuracy_decision", ""),
        "manual_effective_scope_status": manual_accuracy.get("manual_effective_scope_status", ""),
        "manual_corrected_subsector_code": manual_accuracy.get("corrected_subsector_code", ""),
        "manual_corrected_subsector_label": manual_accuracy.get("corrected_subsector_label", ""),
        "manual_corrected_fit_status": manual_accuracy.get("corrected_fit_status", ""),
        "manual_accuracy_confidence": manual_accuracy.get("manual_confidence", ""),
        "manual_review_severity": manual_accuracy.get("review_severity", ""),
        "manual_evidence_summary": manual_accuracy.get("manual_evidence_summary", ""),
        "manual_issue_note": manual_accuracy.get("manual_issue_note", ""),
        "manual_recommended_corrective_action": manual_accuracy.get("recommended_corrective_action_manual", ""),
        "manual_accuracy_source_urls": manual_accuracy.get("source_urls", ""),
        "manual_source_ref_notes": manual_accuracy.get("source_ref_notes", ""),
        "second_pass_review_status": manual_accuracy.get("second_pass_review_status", ""),
        "second_pass_change_type": manual_accuracy.get("second_pass_change_type", ""),
        "second_pass_audit_note": manual_accuracy.get("second_pass_audit_note", ""),
        "second_pass_reviewer_confidence": manual_accuracy.get("second_pass_reviewer_confidence", ""),
        "second_pass_needs_followup": manual_accuracy.get("second_pass_needs_followup", ""),
        "third_pass_audit_verdict": manual_accuracy.get("third_pass_audit_verdict", ""),
        "third_pass_change_type": manual_accuracy.get("third_pass_change_type", ""),
        "third_pass_final_decision": manual_accuracy.get("third_pass_final_decision", ""),
        "third_pass_final_subsector_code": manual_accuracy.get("third_pass_final_subsector_code", ""),
        "third_pass_final_subsector_label": manual_accuracy.get("third_pass_final_subsector_label", ""),
        "third_pass_final_fit_status": manual_accuracy.get("third_pass_final_fit_status", ""),
        "third_pass_audit_note": manual_accuracy.get("third_pass_audit_note", ""),
        "third_pass_confidence": manual_accuracy.get("third_pass_confidence", ""),
        "third_pass_needs_followup": manual_accuracy.get("third_pass_needs_followup", ""),
        "third_pass_reviewed_at": manual_accuracy.get("third_pass_reviewed_at", ""),
        "effective_subsector_code": effective_fields["effective_subsector_code"],
        "effective_subsector_label": effective_fields["effective_subsector_label"],
        "effective_fit_status": effective_fields["effective_fit_status"],
        "effective_scope_status": effective_fields["effective_scope_status"],
        "effective_recommended_action": effective_fields["effective_recommended_action"],
        "product_lane": profile.get("product_lane", ""),
        "product_lane_label": profile.get("product_lane_label", ""),
        "product_name": product.get("product_name", ""),
        "product_description": product.get("description", ""),
        "named_product_count": named_summary.get("named_product_count", "0"),
        "named_products": named_summary.get("named_products", ""),
        "named_product_granularity_summary": named_summary.get("named_product_granularity_summary", ""),
        "named_product_coverage_status": named_summary.get("named_product_coverage_status", ""),
        "named_product_source_types": named_summary.get("named_product_source_types", ""),
        "named_product_evidence_paths": named_summary.get("named_product_evidence_paths", ""),
        "named_product_review_flags": named_summary.get("named_product_review_flags", ""),
        "product_entity_count": product_entity_summary.get("product_entity_count", "0"),
        "specific_product_entity_count": product_entity_summary.get("specific_product_entity_count", "0"),
        "model_or_sku_entity_count": product_entity_summary.get("model_or_sku_entity_count", "0"),
        "product_entities": product_entity_summary.get("product_entities", ""),
        "product_entity_descriptions": product_entity_summary.get("product_entity_descriptions", ""),
        "product_entity_one_sentence_descriptions": product_entity_summary.get("product_entity_one_sentence_descriptions", ""),
        "product_entity_description_quality": product_entity_summary.get("product_entity_description_quality", ""),
        "product_entity_description_cleaning_flags": product_entity_summary.get("product_entity_description_cleaning_flags", ""),
        "product_entity_model_or_sku_names": product_entity_summary.get("product_entity_model_or_sku_names", ""),
        "product_entity_named_product_or_platform_names": product_entity_summary.get("product_entity_named_product_or_platform_names", ""),
        "product_entity_family_names": product_entity_summary.get("product_entity_family_names", ""),
        "product_entity_granularity_summary": product_entity_summary.get("product_entity_granularity_summary", ""),
        "product_entity_source_types": product_entity_summary.get("product_entity_source_types", ""),
        "product_entity_source_trace_summary": product_entity_summary.get("product_entity_source_trace_summary", ""),
        "product_entity_description_source_summary": product_entity_summary.get("product_entity_description_source_summary", ""),
        "product_entity_evidence_path_count": product_entity_summary.get("product_entity_evidence_path_count", "0"),
        "product_entity_source_url_count": product_entity_summary.get("product_entity_source_url_count", "0"),
        "product_entity_description_trace_coverage_rate": product_entity_summary.get("product_entity_description_trace_coverage_rate", "0"),
        "product_entity_cleaning_class_summary": product_entity_summary.get("product_entity_cleaning_class_summary", ""),
        "product_entity_cleaning_decision_summary": product_entity_summary.get("product_entity_cleaning_decision_summary", ""),
        "product_entity_cleaning_methods": product_entity_summary.get("product_entity_cleaning_methods", ""),
        "product_entity_review_flags": product_entity_summary.get("product_entity_review_flags", ""),
        "product_entity_source_trace_review_flags": product_entity_summary.get("product_entity_source_trace_review_flags", ""),
        "product_comparable_row_count": product_comparable_summary.get("product_comparable_row_count", "0"),
        "product_comparable_anchor_product_count": product_comparable_summary.get("product_comparable_anchor_product_count", "0"),
        "product_comparable_valid_peer_product_count": product_comparable_summary.get("product_comparable_valid_peer_product_count", "0"),
        "product_comparable_valid_peer_product_rate": product_comparable_summary.get("product_comparable_valid_peer_product_rate", "0"),
        "product_comparable_top_matches": product_comparable_summary.get("product_comparable_top_matches", ""),
        "product_comparable_relationship_tier_summary": product_comparable_summary.get("product_comparable_relationship_tier_summary", ""),
        "product_comparable_reasoning_decision_summary": product_comparable_summary.get("product_comparable_reasoning_decision_summary", ""),
        "product_comparable_reasoning_methods": product_comparable_summary.get("product_comparable_reasoning_methods", ""),
        "product_comparable_external_reference_tickers": product_comparable_summary.get("product_comparable_external_reference_tickers", ""),
        "product_comparable_review_flags": product_comparable_summary.get("product_comparable_review_flags", ""),
        "product_entity_comparable_row_count": product_entity_comparable_summary.get("product_entity_comparable_row_count", "0"),
        "product_entity_comparable_anchor_entity_count": product_entity_comparable_summary.get("product_entity_comparable_anchor_entity_count", "0"),
        "product_entity_comparable_valid_peer_entity_count": product_entity_comparable_summary.get("product_entity_comparable_valid_peer_entity_count", "0"),
        "product_entity_comparable_valid_peer_entity_rate": product_entity_comparable_summary.get("product_entity_comparable_valid_peer_entity_rate", "0"),
        "product_entity_comparable_strong_peer_count": product_entity_comparable_summary.get("product_entity_comparable_strong_peer_count", "0"),
        "product_entity_comparable_top_matches": product_entity_comparable_summary.get("product_entity_comparable_top_matches", ""),
        "product_entity_comparable_relationship_tier_summary": product_entity_comparable_summary.get("product_entity_comparable_relationship_tier_summary", ""),
        "product_entity_comparable_reasoning_decision_summary": product_entity_comparable_summary.get("product_entity_comparable_reasoning_decision_summary", ""),
        "product_entity_comparable_company_signal_sources": product_entity_comparable_summary.get("product_entity_comparable_company_signal_sources", ""),
        "product_entity_comparable_review_flags": product_entity_comparable_summary.get("product_entity_comparable_review_flags", ""),
        "technology_tags": join_list(product.get("technology_tags", [])),
        "deployment_context": join_list(product.get("deployment_context", [])),
        "customer_use_cases": join_list(product.get("customer_use_cases", [])),
        "source_backed_status": derive_source_backed_status(
            product.get("source_backed_status", ""),
            manual_accuracy,
            manual_revenue_override,
        ),
        "annual_filing_form_type": profile.get("annual_filing_form_type", ""),
        "annual_filing_date": profile.get("annual_filing_date", ""),
        "annual_filing_source_id": profile.get("annual_filing_source_id", ""),
        "sec_cik": str(profile.get("sec", {}).get("cik", "")),
        "sec_sic": str(profile.get("sec", {}).get("sic", "")),
        "sec_sic_description": profile.get("sec", {}).get("sic_description", ""),
        "revenue_context_status": revenue.get("revenue_context_status", ""),
        "manual_override_status": revenue.get("manual_override_status", ""),
        "manual_decision": revenue.get("manual_decision", ""),
        "manual_revenue_override_status": manual_revenue_override.get("manual_revenue_override_status", ""),
        "manual_revenue_override_granularity": manual_revenue_override.get("manual_revenue_granularity", ""),
        "manual_revenue_override_source_urls": manual_revenue_override.get("manual_source_urls", ""),
        "manual_revenue_override_notes": manual_revenue_override.get("manual_notes", ""),
        "manual_fourth_audit_status": "completed" if fourth_audit else "",
        "manual_fourth_audit_review_decision": fourth_audit.get("review_decision", ""),
        "manual_fourth_audit_risk_tier": fourth_audit.get("audit_risk_tier", ""),
        "manual_fourth_audit_issue_flags": fourth_audit.get("audit_issue_flags", ""),
        "manual_fourth_audit_core_peer_eligible": fourth_audit.get("core_software_peer_eligible", ""),
        "manual_fourth_audit_broad_scope": fourth_audit.get("broad_software_computer_services_scope", ""),
        "manual_fourth_audit_needs_numeric_followup": fourth_audit.get("needs_numeric_followup_bool", ""),
        "manual_fourth_audit_source_url": fourth_audit.get("public_source_url", ""),
        "manual_fourth_audit_recommendation": fourth_audit.get("expanded_recommendation", ""),
        "filing_reasoning_coverage_status": filing_reasoning_coverage_status(
            llm_revenue_summary,
            fourth_audit,
            manual_accuracy,
        ),
        "filing_reasoning_coverage_method": filing_reasoning_coverage_method(
            llm_revenue_summary,
            fourth_audit,
            manual_accuracy,
        ),
        "revenue_source_count": str(len(revenue.get("top_revenue_sources", []))),
        "top_revenue_sources": format_top_revenue_sources(revenue.get("top_revenue_sources", [])),
        "quality_score": str(quality.get("quality_score", "")),
        "subsector_fit_status": quality.get("subsector_fit_status", ""),
        "revenue_granularity": quality.get("revenue_granularity", ""),
        "product_detail_level": derive_product_detail_level(
            quality.get("product_detail_level", ""),
            product_entity_summary,
        ),
        "business_change_risk": quality.get("business_change_risk", ""),
        "llm_reasoning_priority": quality.get("llm_reasoning_priority", ""),
        "llm_revenue_reasoning_packet_count": llm_revenue_summary.get("llm_revenue_reasoning_packet_count", "0"),
        "llm_revenue_reasoning_packet_priority": llm_revenue_summary.get("llm_revenue_reasoning_packet_priority", ""),
        "llm_revenue_reasoning_top_questions": llm_revenue_summary.get("llm_revenue_reasoning_top_questions", ""),
        "llm_revenue_reasoning_result_status": llm_revenue_summary.get("llm_revenue_reasoning_result_status", ""),
        "llm_revenue_reasoning_result_confidence": llm_revenue_summary.get("llm_revenue_reasoning_result_confidence", ""),
        "llm_revenue_reasoning_result_summary": llm_revenue_summary.get("llm_revenue_reasoning_result_summary", ""),
        "llm_revenue_reasoning_result_flags": llm_revenue_summary.get("llm_revenue_reasoning_result_flags", ""),
        "quality_review_priority": quality.get("quality_review_priority", ""),
        "pipeline_consistency_score": "",
        "smart_review_priority": "",
        "smart_review_reasons": "",
        "smart_review_queue_rank": "",
        "qa_flags": join_list(quality.get("qa_flags", [])),
        "recommended_next_action": quality.get("recommended_next_action", ""),
    }
    if row["source_backed_status"] == "manual_validated_source_backed":
        row["qa_flags"] = append_token(row.get("qa_flags", ""), "manual_source_backed_status_upgraded")
    if row["product_detail_level"] != str(quality.get("product_detail_level", "") or ""):
        row["qa_flags"] = append_token(row.get("qa_flags", ""), "product_detail_level_derived_from_entity_layer")
    if fourth_audit:
        row["qa_flags"] = append_token(row.get("qa_flags", ""), "manual_fourth_audit_connected")
    add_revenue_source_columns(row, revenue.get("top_revenue_sources", []))
    row.update(build_revenue_disclosure_fields(row))
    row.update(nlp_summary)
    row.update(human_summary)
    return {field: str(row.get(field, "") or "") for field in FINAL_FIELDS}


def derive_source_backed_status(
    source_status: str,
    manual_accuracy: dict[str, Any],
    manual_revenue_override: dict[str, str],
) -> str:
    """Upgrade weak source status when manual review attached explicit source URLs."""
    status = str(source_status or "")
    if status not in {"", "missing_evidence", "generic_business_context", "lane_keyword"}:
        return status
    manual_urls = str(manual_accuracy.get("source_urls", "") or manual_revenue_override.get("manual_source_urls", ""))
    if manual_urls.strip():
        return "manual_validated_source_backed"
    return status


def derive_product_detail_level(
    quality_detail: str,
    product_entity_summary: dict[str, Any],
) -> str:
    """Use the product-entity layer as the display detail standard."""
    model_count = safe_int(product_entity_summary.get("model_or_sku_entity_count"))
    named_count = pipe_item_count(product_entity_summary.get("product_entity_named_product_or_platform_names", ""))
    family_count = pipe_item_count(product_entity_summary.get("product_entity_family_names", ""))
    specific_count = safe_int(product_entity_summary.get("specific_product_entity_count"))
    entity_count = safe_int(product_entity_summary.get("product_entity_count"))
    if model_count > 0:
        return "model_or_sku"
    if named_count > 0:
        return "named_product_or_platform"
    if family_count > 0:
        return "product_family"
    if specific_count > 0:
        return "specific_product_entity"
    if entity_count > 0:
        return "business_line_or_generic_product_entity"
    return str(quality_detail or "")


def pipe_item_count(value: Any) -> int:
    """Count pipe-delimited display values."""
    return len([item for item in str(value or "").split("|") if item.strip()])


def filing_reasoning_coverage_status(
    llm_revenue_summary: dict[str, Any],
    fourth_audit: dict[str, Any],
    manual_accuracy: dict[str, Any],
) -> str:
    """Return combined filing/revenue reasoning coverage without masking the LLM status."""
    if llm_revenue_summary.get("llm_revenue_reasoning_result_status") == "executed":
        return "completed"
    if fourth_audit:
        return "completed"
    if manual_accuracy.get("manual_effective_scope_status") in {
        "current_subsector_adjacent_reference",
        "reclassify_out_of_current_subsector",
    }:
        return "completed"
    if llm_revenue_summary.get("llm_revenue_reasoning_result_status") == "packet_ready_not_executed":
        return "pending"
    return ""


def filing_reasoning_coverage_method(
    llm_revenue_summary: dict[str, Any],
    fourth_audit: dict[str, Any],
    manual_accuracy: dict[str, Any],
) -> str:
    """Return the method that completed filing/revenue reasoning coverage."""
    if llm_revenue_summary.get("llm_revenue_reasoning_result_status") == "executed":
        return "openai_llm_reasoning"
    if fourth_audit:
        return "manual_fourth_audit_backfill"
    if manual_accuracy.get("manual_effective_scope_status") == "current_subsector_adjacent_reference":
        return "manual_adjacent_reference_review"
    if manual_accuracy.get("manual_effective_scope_status") == "reclassify_out_of_current_subsector":
        return "manual_reclassification_review"
    if llm_revenue_summary.get("llm_revenue_reasoning_result_status") == "packet_ready_not_executed":
        return "packet_ready_not_executed"
    return ""


def effective_manual_fields(
    config: dict[str, Any],
    quality: dict[str, Any],
    manual_accuracy: dict[str, Any],
) -> dict[str, str]:
    """Return effective classification fields after manual accuracy review."""
    corrected_code = manual_accuracy.get("corrected_subsector_code", "")
    corrected_label = manual_accuracy.get("corrected_subsector_label", "")
    corrected_fit = manual_accuracy.get("corrected_fit_status", "")
    scope = manual_accuracy.get("manual_effective_scope_status", "")
    recommended = manual_accuracy.get("recommended_corrective_action_manual", "")
    if manual_accuracy.get("manual_accuracy_review_status"):
        return {
            "effective_subsector_code": corrected_code or config["code"],
            "effective_subsector_label": corrected_label or config["label"],
            "effective_fit_status": corrected_fit or quality.get("subsector_fit_status", ""),
            "effective_scope_status": scope or "manual_review_recorded",
            "effective_recommended_action": recommended or quality.get("recommended_next_action", ""),
        }
    return {
        "effective_subsector_code": config["code"],
        "effective_subsector_label": config["label"],
        "effective_fit_status": quality.get("subsector_fit_status", ""),
        "effective_scope_status": "machine_classification_unreviewed",
        "effective_recommended_action": quality.get("recommended_next_action", ""),
    }


def empty_manual_accuracy_summary() -> dict[str, str]:
    """Return blank manual accuracy review fields."""
    return {
        "manual_accuracy_review_status": "",
        "manual_accuracy_decision": "",
        "manual_effective_scope_status": "",
        "corrected_subsector_code": "",
        "corrected_subsector_label": "",
        "corrected_fit_status": "",
        "manual_confidence": "",
        "review_severity": "",
        "manual_evidence_summary": "",
        "manual_issue_note": "",
        "recommended_corrective_action_manual": "",
        "source_urls": "",
        "source_ref_notes": "",
        "second_pass_review_status": "",
        "second_pass_change_type": "",
        "second_pass_audit_note": "",
        "second_pass_reviewer_confidence": "",
        "second_pass_needs_followup": "",
        "third_pass_audit_verdict": "",
        "third_pass_change_type": "",
        "third_pass_final_decision": "",
        "third_pass_final_subsector_code": "",
        "third_pass_final_subsector_label": "",
        "third_pass_final_fit_status": "",
        "third_pass_audit_note": "",
        "third_pass_confidence": "",
        "third_pass_needs_followup": "",
        "third_pass_reviewed_at": "",
    }


def build_named_product_summary_by_ticker(records: list[dict[str, Any]]) -> dict[str, dict[str, str]]:
    """Build per-company named-product summaries."""
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for record in records:
        ticker = record.get("ticker", "")
        if ticker:
            grouped.setdefault(ticker.upper(), []).append(record)
    return {
        ticker: summarize_named_product_items(items)
        for ticker, items in grouped.items()
    }


def summarize_named_product_items(items: list[dict[str, Any]]) -> dict[str, str]:
    """Summarize one company's product-name layer rows."""
    sorted_items = sorted(items, key=named_product_sort_key)
    product_source = [
        item
        for item in sorted_items
        if item.get("granularity_level") not in {"business_line_or_generic_product", "lane_definition_fallback"}
    ] or sorted_items
    product_names = dedupe_text(item.get("product_name", "") for item in product_source)
    granularity_counts = Counter(item.get("granularity_level", "") for item in sorted_items if item.get("granularity_level"))
    source_types = dedupe_text(item.get("source_type", "") for item in sorted_items)
    evidence_paths = dedupe_text(item.get("evidence_path", "") for item in sorted_items if item.get("evidence_path"))
    coverage_statuses = dedupe_text(item.get("coverage_status", "") for item in sorted_items if item.get("coverage_status"))
    review_flags = build_company_named_product_flags(coverage_statuses, evidence_paths, product_names)
    return {
        "named_product_count": str(len(product_names)),
        "named_products": " | ".join(product_names),
        "named_product_granularity_summary": " | ".join(f"{key}:{value}" for key, value in sorted(granularity_counts.items())),
        "named_product_coverage_status": " | ".join(coverage_statuses),
        "named_product_source_types": " | ".join(source_types),
        "named_product_evidence_paths": " | ".join(evidence_paths[:12]),
        "named_product_review_flags": " | ".join(review_flags),
    }


def build_company_named_product_flags(
    coverage_statuses: list[str],
    evidence_paths: list[str],
    product_names: list[str],
) -> list[str]:
    """Return company-level named-product review flags."""
    flags = []
    if "source_backed_lane_family" in coverage_statuses:
        flags.append("source_backed_lane_family_only")
    if "business_line_generic_only" in coverage_statuses:
        flags.append("business_line_generic_only")
    if "lane_definition_fallback_only" in coverage_statuses:
        flags.append("lane_definition_fallback_only")
    if product_names and not evidence_paths:
        flags.append("missing_product_evidence_path")
    return flags


def named_product_sort_key(item: dict[str, Any]) -> tuple[int, int, int, float, str]:
    """Sort named-product layer records by source rank and specificity."""
    granularity_order = {
        "named_product_or_platform": 1,
        "product_family": 2,
        "service_line": 3,
        "business_line_or_generic_product": 4,
        "lane_definition_fallback": 5,
    }
    source_type_order = {
        "revenue_product_record": 1,
        "important_product_name": 2,
        "matched_term_expansion": 3,
        "source_backed_lane_catalog": 4,
        "lane_definition_fallback": 5,
    }
    rank_raw = item.get("revenue_source_rank", "")
    rank = int(rank_raw) if str(rank_raw).isdigit() else 99
    granularity_rank = granularity_order.get(item.get("granularity_level", ""), 99)
    source_rank = source_type_order.get(item.get("source_type", ""), 99)
    confidence = float(item.get("confidence") or 0)
    return (rank, granularity_rank, source_rank, -confidence, item.get("product_name", ""))


def empty_named_product_summary() -> dict[str, str]:
    """Return blank named-product summary columns."""
    return {
        "named_product_count": "0",
        "named_products": "",
        "named_product_granularity_summary": "",
        "named_product_coverage_status": "",
        "named_product_source_types": "",
        "named_product_evidence_paths": "",
        "named_product_review_flags": "",
    }


def build_product_entity_summary_by_ticker(records: list[dict[str, Any]]) -> dict[str, dict[str, str]]:
    """Build per-company product-entity summaries."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        ticker = record.get("ticker", "")
        if ticker:
            grouped.setdefault(ticker.upper(), []).append(record)
    return {
        ticker: summarize_product_entity_items(items)
        for ticker, items in grouped.items()
    }


def summarize_product_entity_items(items: list[dict[str, Any]]) -> dict[str, str]:
    """Summarize product entity rows for one company."""
    sorted_items = sorted(items, key=product_entity_sort_key)
    kept_items = [
        item
        for item in sorted_items
        if item.get("entity_cleaning_decision", "keep") in {"keep", "keep_rename", "keep_as_family"}
    ] or sorted_items
    named_or_specific = [
        item
        for item in kept_items
        if item.get("entity_granularity") in {"model_or_sku", "named_product_or_platform", "product_family"}
    ] or kept_items
    entity_names = dedupe_text(effective_entity_name(item) for item in named_or_specific)
    entity_descriptions = dedupe_text(format_product_entity_description(item) for item in named_or_specific)
    one_sentence_descriptions = dedupe_text(
        format_product_entity_one_sentence_description(item) for item in named_or_specific
    )
    granularity_counts = Counter(item.get("entity_granularity", "") for item in sorted_items if item.get("entity_granularity"))
    source_types = dedupe_text(item.get("entity_source_type", "") for item in sorted_items if item.get("entity_source_type"))
    source_trace_counts = Counter(source_trace_label(item) for item in kept_items if source_trace_label(item))
    description_source_counts = Counter(source_trace_label(item) for item in kept_items if item.get("entity_description") and source_trace_label(item))
    evidence_paths = dedupe_text(item.get("evidence_path", "") for item in kept_items if item.get("evidence_path"))
    source_urls = dedupe_text(item.get("source_url", "") for item in kept_items if item.get("source_url"))
    cleaning_classes = Counter(item.get("entity_cleaning_class", "") for item in sorted_items if item.get("entity_cleaning_class"))
    cleaning_decisions = Counter(item.get("entity_cleaning_decision", "") for item in sorted_items if item.get("entity_cleaning_decision"))
    cleaning_methods = dedupe_text(item.get("entity_cleaning_method", "") for item in sorted_items if item.get("entity_cleaning_method"))
    review_flags = dedupe_text(item.get("review_flag", "") for item in sorted_items if item.get("review_flag"))
    specific_names = dedupe_text(
        effective_entity_name(item)
        for item in kept_items
        if item.get("entity_granularity") in {"model_or_sku", "named_product_or_platform"}
    )
    model_names = dedupe_text(
        effective_entity_name(item)
        for item in kept_items
        if item.get("entity_granularity") == "model_or_sku"
    )
    named_platform_names = dedupe_text(
        effective_entity_name(item)
        for item in kept_items
        if item.get("entity_granularity") == "named_product_or_platform"
    )
    family_names = dedupe_text(
        effective_entity_name(item)
        for item in kept_items
        if item.get("entity_granularity") == "product_family"
    )
    traced_description_count = sum(
        1
        for item in kept_items
        if item.get("entity_description") and (item.get("evidence_path") or item.get("source_url"))
    )
    description_trace_rate = traced_description_count / len(kept_items) if kept_items else 0
    source_trace_flags = build_product_entity_source_trace_flags(
        kept_items,
        model_names,
        named_platform_names,
        family_names,
        description_trace_rate,
    )
    description_quality = build_product_entity_description_quality_fields(
        kept_items,
        one_sentence_descriptions,
    )
    return {
        "product_entity_count": str(len(entity_names)),
        "specific_product_entity_count": str(len(specific_names)),
        "model_or_sku_entity_count": str(len(model_names)),
        "product_entities": " | ".join(entity_names[:40]),
        "product_entity_descriptions": " | ".join(entity_descriptions[:20]),
        "product_entity_one_sentence_descriptions": " | ".join(one_sentence_descriptions[:20]),
        "product_entity_description_quality": description_quality["product_entity_description_quality"],
        "product_entity_description_cleaning_flags": description_quality["product_entity_description_cleaning_flags"],
        "product_entity_model_or_sku_names": " | ".join(model_names[:40]),
        "product_entity_named_product_or_platform_names": " | ".join(named_platform_names[:40]),
        "product_entity_family_names": " | ".join(family_names[:40]),
        "product_entity_granularity_summary": format_counter(granularity_counts),
        "product_entity_source_types": " | ".join(source_types),
        "product_entity_source_trace_summary": format_counter(source_trace_counts),
        "product_entity_description_source_summary": format_counter(description_source_counts),
        "product_entity_evidence_path_count": str(len(evidence_paths)),
        "product_entity_source_url_count": str(len(source_urls)),
        "product_entity_description_trace_coverage_rate": f"{description_trace_rate:.4f}",
        "product_entity_cleaning_class_summary": format_counter(cleaning_classes),
        "product_entity_cleaning_decision_summary": format_counter(cleaning_decisions),
        "product_entity_cleaning_methods": " | ".join(cleaning_methods),
        "product_entity_review_flags": " | ".join(review_flags[:12]),
        "product_entity_source_trace_review_flags": " | ".join(source_trace_flags),
    }


def source_trace_label(item: dict[str, Any]) -> str:
    """Return a compact source trace label for an entity row."""
    source_type = item.get("entity_source_type", "") or "unknown_source"
    if item.get("source_url"):
        return f"{source_type}:url"
    if item.get("evidence_path"):
        return f"{source_type}:local_evidence"
    return f"{source_type}:untraced"


def build_product_entity_source_trace_flags(
    kept_items: list[dict[str, Any]],
    model_names: list[str],
    named_platform_names: list[str],
    family_names: list[str],
    description_trace_rate: float,
) -> list[str]:
    """Build source trace and granularity review flags."""
    flags = []
    if kept_items and not model_names and not named_platform_names:
        flags.append("product_family_only_no_specific_named_entity")
    elif kept_items and not model_names:
        flags.append("no_model_or_sku_entity")
    if family_names and len(family_names) > len(model_names) + len(named_platform_names):
        flags.append("family_entities_dominate")
    if description_trace_rate < 0.80:
        flags.append("low_description_trace_coverage")
    if any(not item.get("evidence_path") and not item.get("source_url") for item in kept_items):
        flags.append("has_untraced_entity_description")
    if any(item.get("entity_source_type") == "source_backed_lane_catalog" for item in kept_items):
        flags.append("has_generated_lane_catalog_entities")
    return flags


def product_entity_sort_key(item: dict[str, Any]) -> tuple[int, int, int, int, float, str]:
    """Sort product entity rows by source quality and specificity."""
    decision_order = {
        "keep": 1,
        "keep_rename": 1,
        "keep_as_family": 2,
        "hide_from_final_summary": 5,
        "reject_or_review": 6,
    }
    granularity_order = {
        "model_or_sku": 1,
        "named_product_or_platform": 2,
        "product_family": 3,
        "service_line": 4,
        "business_line_or_generic_product": 5,
        "lane_definition_fallback": 6,
    }
    source_order = {
        "official_company_product_page": 1,
        "revenue_product_record": 2,
        "important_product_name": 3,
        "text_extracted_product_entity": 4,
        "matched_term_expansion": 5,
        "source_backed_lane_catalog": 6,
        "lane_definition_fallback": 7,
    }
    rank_raw = item.get("revenue_source_rank", "")
    rank = int(rank_raw) if str(rank_raw).isdigit() else 99
    granularity_rank = granularity_order.get(item.get("entity_granularity", ""), 99)
    source_rank = source_order.get(item.get("entity_source_type", ""), 99)
    confidence = float(item.get("confidence") or 0)
    decision_rank = decision_order.get(item.get("entity_cleaning_decision", "keep"), 3)
    return (rank, decision_rank, granularity_rank, source_rank, -confidence, effective_entity_name(item))


def format_product_entity_description(item: dict[str, Any]) -> str:
    """Format one concise entity description."""
    name = effective_entity_name(item)
    description = item.get("entity_description", "")
    if not name:
        return ""
    if description:
        return f"{name}: {description[:260]}"
    return name


def format_product_entity_one_sentence_description(item: dict[str, Any]) -> str:
    """Format one clean product-entity description for analyst-facing output."""
    name = effective_entity_name(item)
    if not name:
        return ""
    description = clean_product_entity_description_text(item.get("entity_description", ""))
    if not description:
        parent_description = clean_product_entity_description_text(item.get("parent_product_description", ""))
        parent_name = item.get("parent_product_name", "")
        if parent_description:
            description = parent_description
        elif parent_name:
            description = f"Product entity associated with {parent_name}."
        else:
            description = "Product entity in the company's technology portfolio."
    return trim_sentence(f"{name}: {description}", max_length=220)


def clean_product_entity_description_text(value: str) -> str:
    """Return a deterministic one-sentence description from filing or webpage text."""
    text = normalize_description_text(value)
    if not text:
        return ""
    text = remove_description_boilerplate(text)
    candidates = candidate_description_sentences(text)
    if not candidates:
        return ""
    best = max(candidates, key=description_sentence_score)
    if is_low_value_clean_sentence(best):
        return ""
    return ensure_sentence(trim_sentence(best, max_length=180))


def normalize_description_text(value: str) -> str:
    """Normalize raw description text without changing meaning."""
    text = str(value or "").replace("\u200b", " ")
    text = re.sub(r"\s+", " ", text).strip(" |;:-")
    return text


def remove_description_boilerplate(text: str) -> str:
    """Remove repeated website-navigation boilerplate from entity descriptions."""
    replacements = [
        r"\bSouth Korea China Technology Back\b",
        r"\bTechnology overview\b",
        r"\bAll about chips Back\b",
        r"\bAll about chips overview\b",
        r"\bThe basics\b",
        r"\bHow microchips are made\b",
        r"\bMoore'?s Law\b",
        r"\bLithography principles Back\b",
        r"\bLithography principles overview\b",
        r"\bProducts Solutions About Us\b",
        r"\bHome Products\b",
        r"\bAbout Us Careers Company Investors Newsroom\b",
        r"\bCareers Company Investors Newsroom\b",
        r"\bView all [^.]{0,80}?Products\b",
        r"\bFeatures and Benefits Applications\b",
        r"\bExplore inside an\b",
        r"\bcopyright\s+\d{4}\b",
        r"\b\u00a9\s*\d{4}\b",
    ]
    cleaned = text
    for pattern in replacements:
        cleaned = re.sub(pattern, " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" |;:-")
    return cleaned


def candidate_description_sentences(text: str) -> list[str]:
    """Split text into scored sentence candidates."""
    if not text:
        return []
    normalized = re.sub(r"\s+", " ", text)
    chunks = re.split(r"(?<=[.!?])\s+|\s+\|\s+|;\s+", normalized)
    candidates = []
    for chunk in chunks:
        candidate = refine_description_candidate(chunk.strip(" |;:-"))
        if not candidate or len(candidate) < 18:
            continue
        if is_boilerplate_sentence(candidate):
            continue
        candidates.append(candidate)
    if not candidates and len(normalized) >= 18 and not is_boilerplate_sentence(normalized):
        candidates.append(normalized)
    return candidates


def refine_description_candidate(candidate: str) -> str:
    """Remove leading page chrome from a candidate sentence."""
    text = candidate.strip(" |;:-")
    lowered = text.lower()
    if " to generate " in lowered and "+" in text:
        index = lowered.find(" to generate ")
        text = text[index + 1 :].strip()
    if " what is lithography" in lowered:
        index = lowered.find(" what is lithography")
        text = text[index + 1 :].strip()
    return re.sub(r"\s+", " ", text).strip(" |;:-")


def is_boilerplate_sentence(sentence: str) -> bool:
    """Return whether a sentence is mostly navigation or page chrome."""
    lowered = sentence.lower()
    boilerplate_terms = [
        "home",
        "overview",
        "careers",
        "investors",
        "newsroom",
        "view all",
        "about us",
        "related products",
        "compliance",
    ]
    return sum(term in lowered for term in boilerplate_terms) >= 3


def is_low_value_clean_sentence(sentence: str) -> bool:
    """Return whether a cleaned sentence still looks like a page-menu fragment."""
    lowered = sentence.lower().strip()
    fragment_signals = [
        "light & lasers",
        "lenses &",
        "rayleigh criterion",
    ]
    if lowered.endswith("&") or lowered.endswith("&."):
        return True
    if any(signal in lowered for signal in fragment_signals):
        return True
    words = re.findall(r"[A-Za-z0-9]+", sentence)
    if len(words) <= 5 and not any(char.isdigit() for char in sentence):
        return True
    return False


def description_sentence_score(sentence: str) -> tuple[int, int, int]:
    """Score useful product-description sentences over navigation snippets."""
    lowered = sentence.lower()
    product_terms = [
        "system",
        "platform",
        "equipment",
        "tool",
        "wafer",
        "lithography",
        "metrology",
        "inspection",
        "software",
        "analyzer",
        "sensor",
        "test",
        "etch",
        "deposition",
        "process",
        "module",
        "laser",
        "vision",
        "semiconductor",
        "manufacturing",
    ]
    useful = sum(term in lowered for term in product_terms)
    penalty = 2 if is_snippet_like_description(sentence) else 0
    length_score = min(len(sentence), 180)
    return (useful - penalty, -abs(110 - length_score), -len(sentence))


def is_snippet_like_description(value: str) -> bool:
    """Return whether text looks like a webpage snippet rather than a description."""
    lowered = normalize_description_text(value).lower()
    signals = [
        "home products",
        "products solutions about us",
        "careers company investors newsroom",
        "technology back",
        "view all",
        "features and benefits applications",
        "related products",
        "\u00a9",
        "copyright",
    ]
    return any(signal in lowered for signal in signals) or len(lowered) > 320


def ensure_sentence(value: str) -> str:
    """Ensure description output reads as a sentence."""
    text = value.strip()
    if not text:
        return ""
    if text[-1] not in ".!?":
        text += "."
    return text


def trim_sentence(value: str, max_length: int) -> str:
    """Trim text to a readable sentence-length boundary."""
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(text) <= max_length:
        return text
    trimmed = text[: max_length - 1].rstrip(" ,;:-")
    sentence_end = max(trimmed.rfind("."), trimmed.rfind("?"), trimmed.rfind("!"))
    if sentence_end >= 80:
        return trimmed[: sentence_end + 1]
    return trimmed + "."


def build_product_entity_description_quality_fields(
    kept_items: list[dict[str, Any]],
    one_sentence_descriptions: list[str],
) -> dict[str, str]:
    """Build productized quality fields for entity descriptions."""
    flags = []
    if not one_sentence_descriptions:
        flags.append("missing_clean_one_sentence_descriptions")
    if any(is_snippet_like_description(item.get("entity_description", "")) for item in kept_items):
        flags.append("snippet_like_descriptions_cleaned")
    if any(item.get("entity_source_type") == "official_company_product_page" for item in kept_items):
        flags.append("official_site_descriptions_present")
    if any(item.get("entity_source_type") == "text_extracted_product_entity" for item in kept_items):
        flags.append("filing_text_descriptions_present")
    if any(not item.get("entity_description", "") for item in kept_items):
        flags.append("fallback_description_used")
    if not flags:
        flags.append("no_description_cleaning_flags")
    quality = (
        "clean_one_sentence_descriptions_available"
        if one_sentence_descriptions
        else "needs_manual_description_review"
    )
    return {
        "product_entity_description_quality": quality,
        "product_entity_description_cleaning_flags": " | ".join(dedupe_text(flags)),
    }


def effective_entity_name(item: dict[str, Any]) -> str:
    """Return cleaned entity name when available."""
    return item.get("cleaned_entity_name", "") or item.get("entity_name", "")


def empty_product_entity_summary() -> dict[str, str]:
    """Return blank product entity summary columns."""
    return {
        "product_entity_count": "0",
        "specific_product_entity_count": "0",
        "model_or_sku_entity_count": "0",
        "product_entities": "",
        "product_entity_descriptions": "",
        "product_entity_one_sentence_descriptions": "",
        "product_entity_description_quality": "",
        "product_entity_description_cleaning_flags": "",
        "product_entity_model_or_sku_names": "",
        "product_entity_named_product_or_platform_names": "",
        "product_entity_family_names": "",
        "product_entity_granularity_summary": "",
        "product_entity_source_types": "",
        "product_entity_source_trace_summary": "",
        "product_entity_description_source_summary": "",
        "product_entity_evidence_path_count": "0",
        "product_entity_source_url_count": "0",
        "product_entity_description_trace_coverage_rate": "0",
        "product_entity_cleaning_class_summary": "",
        "product_entity_cleaning_decision_summary": "",
        "product_entity_cleaning_methods": "",
        "product_entity_review_flags": "",
        "product_entity_source_trace_review_flags": "",
    }


def build_product_comparable_summary_by_anchor(records: list[dict[str, Any]]) -> dict[tuple[str, str], dict[str, str]]:
    """Build product-comparable summaries keyed by company and anchor subsector."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        ticker = record.get("anchor_ticker", "")
        anchor_code = record.get("anchor_subsector_code", "")
        if ticker and anchor_code:
            grouped.setdefault((ticker.upper(), anchor_code), []).append(record)
    return {
        key: summarize_product_comparable_items(items)
        for key, items in grouped.items()
    }


def comparable_target_subsector_code(source_subsector_code: str, manual_accuracy: dict[str, Any]) -> str:
    """Return the subsector whose comparable layer should summarize the row."""
    corrected_code = manual_accuracy.get("corrected_subsector_code", "")
    if (
        manual_accuracy.get("manual_effective_scope_status") == "reclassify_to_technology_hardware_subsector"
        and corrected_code in {"10102010", "10102015", "10102020", "10102030", "10102035"}
    ):
        return corrected_code
    return source_subsector_code


def summarize_product_comparable_items(items: list[dict[str, Any]]) -> dict[str, str]:
    """Summarize product-level comparable rows for one company."""
    anchor_keys = {
        (item.get("anchor_revenue_source_rank", ""), item.get("anchor_product_name", ""))
        for item in items
        if item.get("anchor_product_name")
    }
    valid_peer_keys = {
        (item.get("anchor_revenue_source_rank", ""), item.get("anchor_product_name", ""))
        for item in items
        if item.get("anchor_product_name") and item.get("peer_ticker")
    }
    best_by_anchor = {}
    for item in items:
        if not item.get("peer_ticker"):
            continue
        key = (item.get("anchor_revenue_source_rank", ""), item.get("anchor_product_name", ""))
        current = best_by_anchor.get(key)
        if current is None or product_comparable_sort_key(item) < product_comparable_sort_key(current):
            best_by_anchor[key] = item
    top_matches = [
        format_product_comparable_match(item)
        for item in sorted(best_by_anchor.values(), key=product_comparable_sort_key)[:14]
    ]
    external_tickers = dedupe_text(
        item.get("peer_ticker", "")
        for item in items
        if str(item.get("peer_is_external_reference", "")).lower() == "true" and item.get("peer_ticker")
    )
    relationship_tiers = Counter(item.get("product_relationship_tier", "") for item in items if item.get("product_relationship_tier"))
    reasoning_decisions = Counter(item.get("reasoning_decision", "") for item in items if item.get("reasoning_decision"))
    reasoning_methods = dedupe_text(item.get("reasoning_method", "") for item in items if item.get("reasoning_method"))
    review_flags = build_product_comparable_flags(items)
    rate = len(valid_peer_keys) / len(anchor_keys) if anchor_keys else 0
    return {
        "product_comparable_row_count": str(len(items)),
        "product_comparable_anchor_product_count": str(len(anchor_keys)),
        "product_comparable_valid_peer_product_count": str(len(valid_peer_keys)),
        "product_comparable_valid_peer_product_rate": f"{rate:.4f}",
        "product_comparable_top_matches": " | ".join(top_matches),
        "product_comparable_relationship_tier_summary": format_counter(relationship_tiers),
        "product_comparable_reasoning_decision_summary": format_counter(reasoning_decisions),
        "product_comparable_reasoning_methods": " | ".join(reasoning_methods),
        "product_comparable_external_reference_tickers": " | ".join(external_tickers),
        "product_comparable_review_flags": " | ".join(review_flags),
    }


def product_comparable_sort_key(item: dict[str, Any]) -> tuple[int, int, float, str, str]:
    """Sort product-comparable rows by review strength and score."""
    status_rank = {
        "human_validated": 1,
        "model_supported": 2,
        "high_confidence_model_supported": 2,
        "human_review_recommended": 3,
        "human_review_required": 4,
    }.get(item.get("review_status", ""), 9)
    confidence_rank = {"high": 1, "medium": 2, "low": 3, "": 9}.get(item.get("confidence_label", ""), 9)
    score = float(item.get("product_similarity_score") or 0)
    return (status_rank, confidence_rank, -score, item.get("anchor_product_name", ""), item.get("peer_ticker", ""))


def format_product_comparable_match(item: dict[str, Any]) -> str:
    """Format one compact product-comparable match."""
    score = item.get("product_similarity_score", "")
    return (
        f"{item.get('anchor_product_name', '')} -> "
        f"{item.get('peer_ticker', '')} {item.get('peer_product_name', '')}"
        f" ({score},{item.get('confidence_label', '')},{item.get('comparison_type', '')})"
    )


def build_product_comparable_flags(items: list[dict[str, Any]]) -> list[str]:
    """Build company-level product-comparable review flags."""
    flags = []
    if any(item.get("comparison_type") == "no_product_peer_candidate" for item in items):
        flags.append("has_product_without_peer_candidate")
    if any("human_review_recommended" in item.get("review_flag", "") for item in items):
        flags.append("has_human_review_recommended_product_matches")
    if any("retrieval_only_no_company_pair_signal" in item.get("review_flag", "") for item in items):
        flags.append("has_retrieval_only_product_matches")
    if any("external_reference_not_in_company_universe" in item.get("review_flag", "") for item in items):
        flags.append("uses_external_reference_companies")
    return flags


def empty_product_comparable_summary() -> dict[str, str]:
    """Return blank product-comparable summary columns."""
    return {
        "product_comparable_row_count": "0",
        "product_comparable_anchor_product_count": "0",
        "product_comparable_valid_peer_product_count": "0",
        "product_comparable_valid_peer_product_rate": "0",
        "product_comparable_top_matches": "",
        "product_comparable_relationship_tier_summary": "",
        "product_comparable_reasoning_decision_summary": "",
        "product_comparable_reasoning_methods": "",
        "product_comparable_external_reference_tickers": "",
        "product_comparable_review_flags": "",
    }


def build_product_entity_comparable_summary_by_anchor(records: list[dict[str, Any]]) -> dict[tuple[str, str], dict[str, str]]:
    """Build product-entity comparable summaries keyed by company and anchor subsector."""
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for record in records:
        ticker = record.get("anchor_ticker", "")
        anchor_code = record.get("anchor_subsector_code", "")
        if ticker and anchor_code:
            grouped.setdefault((ticker.upper(), anchor_code), []).append(record)
    return {
        key: summarize_product_entity_comparable_items(items)
        for key, items in grouped.items()
    }


def summarize_product_entity_comparable_items(items: list[dict[str, Any]]) -> dict[str, str]:
    """Summarize entity-level comparable rows for one company."""
    anchor_keys = {
        (
            item.get("anchor_revenue_source_rank", ""),
            item.get("anchor_cleaned_entity_name", "") or item.get("anchor_entity_name", ""),
        )
        for item in items
        if item.get("anchor_cleaned_entity_name") or item.get("anchor_entity_name")
    }
    valid_peer_keys = {
        (
            item.get("anchor_revenue_source_rank", ""),
            item.get("anchor_cleaned_entity_name", "") or item.get("anchor_entity_name", ""),
        )
        for item in items
        if item.get("peer_ticker") and (item.get("anchor_cleaned_entity_name") or item.get("anchor_entity_name"))
    }
    best_by_anchor = {}
    for item in items:
        if not item.get("peer_ticker"):
            continue
        key = (
            item.get("anchor_revenue_source_rank", ""),
            item.get("anchor_cleaned_entity_name", "") or item.get("anchor_entity_name", ""),
        )
        current = best_by_anchor.get(key)
        if current is None or product_entity_comparable_sort_key(item) < product_entity_comparable_sort_key(current):
            best_by_anchor[key] = item
    top_matches = [
        format_product_entity_comparable_match(item)
        for item in sorted(best_by_anchor.values(), key=product_entity_comparable_sort_key)[:14]
    ]
    relationship_tiers = Counter(item.get("product_relationship_tier", "") for item in items if item.get("product_relationship_tier"))
    reasoning_decisions = Counter(item.get("reasoning_decision", "") for item in items if item.get("reasoning_decision"))
    signal_sources = dedupe_text(item.get("company_pair_signal_source", "") for item in items if item.get("company_pair_signal_source"))
    strong_count = sum(
        1
        for item in items
        if item.get("peer_ticker") and item.get("product_relationship_tier") in {"core_entity_peer", "partial_entity_peer"}
    )
    review_flags = build_product_entity_comparable_flags(items)
    rate = len(valid_peer_keys) / len(anchor_keys) if anchor_keys else 0
    return {
        "product_entity_comparable_row_count": str(len(items)),
        "product_entity_comparable_anchor_entity_count": str(len(anchor_keys)),
        "product_entity_comparable_valid_peer_entity_count": str(len(valid_peer_keys)),
        "product_entity_comparable_valid_peer_entity_rate": f"{rate:.4f}",
        "product_entity_comparable_strong_peer_count": str(strong_count),
        "product_entity_comparable_top_matches": " | ".join(top_matches),
        "product_entity_comparable_relationship_tier_summary": format_counter(relationship_tiers),
        "product_entity_comparable_reasoning_decision_summary": format_counter(reasoning_decisions),
        "product_entity_comparable_company_signal_sources": " | ".join(signal_sources),
        "product_entity_comparable_review_flags": " | ".join(review_flags),
    }


def product_entity_comparable_sort_key(item: dict[str, Any]) -> tuple[int, int, int, float, str, str]:
    """Sort entity-comparable rows by relationship strength and score."""
    status_rank = {
        "human_validated": 1,
        "model_supported": 2,
        "high_confidence_model_supported": 2,
        "human_review_recommended": 3,
        "human_review_required": 4,
    }.get(item.get("review_status", ""), 9)
    tier_rank = {
        "core_entity_peer": 1,
        "partial_entity_peer": 2,
        "adjacent_entity_reference": 3,
        "broad_reference_or_review": 4,
        "reject_or_manual_review": 5,
        "no_candidate": 6,
    }.get(item.get("product_relationship_tier", ""), 9)
    confidence_rank = {"high": 1, "medium": 2, "low": 3, "": 9}.get(item.get("confidence_label", ""), 9)
    score = float(item.get("entity_similarity_score") or 0)
    return (
        tier_rank,
        status_rank,
        confidence_rank,
        -score,
        item.get("anchor_cleaned_entity_name", "") or item.get("anchor_entity_name", ""),
        item.get("peer_ticker", ""),
    )


def format_product_entity_comparable_match(item: dict[str, Any]) -> str:
    """Format one compact entity-comparable match."""
    anchor_name = item.get("anchor_cleaned_entity_name", "") or item.get("anchor_entity_name", "")
    peer_name = item.get("peer_cleaned_entity_name", "") or item.get("peer_entity_name", "")
    score = item.get("entity_similarity_score", "")
    tier = item.get("product_relationship_tier", "")
    return (
        f"{anchor_name} -> "
        f"{item.get('peer_ticker', '')} {peer_name}"
        f" ({score},{item.get('confidence_label', '')},{tier})"
    )


def build_product_entity_comparable_flags(items: list[dict[str, Any]]) -> list[str]:
    """Build company-level entity-comparable review flags."""
    flags = []
    if any(item.get("comparison_type") == "no_entity_peer_candidate" for item in items):
        flags.append("has_entity_without_peer_candidate")
    if any("human_review_recommended" in item.get("review_flag", "") for item in items):
        flags.append("has_human_review_recommended_entity_matches")
    if any("retrieval_only_no_company_pair_signal" in item.get("review_flag", "") for item in items):
        flags.append("has_retrieval_only_entity_matches")
    if any("cross_subsector_entity_match" in item.get("review_flag", "") for item in items):
        flags.append("has_cross_subsector_entity_matches")
    if any("Software/platform overlap is too broad" in item.get("reasoning_summary", "") for item in items):
        flags.append("has_broad_software_platform_entity_matches")
    return flags


def empty_product_entity_comparable_summary() -> dict[str, str]:
    """Return blank entity-comparable summary columns."""
    return {
        "product_entity_comparable_row_count": "0",
        "product_entity_comparable_anchor_entity_count": "0",
        "product_entity_comparable_valid_peer_entity_count": "0",
        "product_entity_comparable_valid_peer_entity_rate": "0",
        "product_entity_comparable_strong_peer_count": "0",
        "product_entity_comparable_top_matches": "",
        "product_entity_comparable_relationship_tier_summary": "",
        "product_entity_comparable_reasoning_decision_summary": "",
        "product_entity_comparable_company_signal_sources": "",
        "product_entity_comparable_review_flags": "",
    }


def load_manual_revenue_override_index() -> dict[tuple[str, str], dict[str, str]]:
    """Load manual revenue top-3 overrides keyed by ticker and active subsector."""
    if not MANUAL_REVENUE_OVERRIDE_PATH.exists():
        return {}
    payload = load_json(MANUAL_REVENUE_OVERRIDE_PATH)
    output = {}
    for record in payload.get("records", []):
        ticker = str(record.get("ticker", "")).upper()
        code = str(record.get("active_subsector_code", ""))
        if ticker and code:
            output[(ticker, code)] = {key: str(value or "") for key, value in record.items()}
    return output


def build_fourth_audit_index(records: list[dict[str, Any]]) -> dict[str, dict[str, str]]:
    """Build fourth-pass manual audit index keyed by ticker."""
    output = {}
    for record in records:
        ticker = str(record.get("ticker", "")).upper()
        if ticker:
            output[ticker] = {key: str(value or "") for key, value in record.items()}
    return output


def apply_manual_revenue_override(revenue: dict[str, Any], override: dict[str, str]) -> dict[str, Any]:
    """Apply manual top-3 revenue review without inventing undisclosed amounts."""
    if not override:
        return revenue
    updated = dict(revenue or {})
    sources = [dict(source) for source in updated.get("top_revenue_sources", [])]
    parsed_names = parse_top_revenue_source_names(override.get("top_revenue_sources", ""))
    for index in range(3):
        manual_value = override.get(f"manual_source_{index + 1}_revenue", "")
        manual_name = parsed_names[index] if index < len(parsed_names) else ""
        if not manual_value and not manual_name:
            continue
        while len(sources) <= index:
            name = manual_name or f"Source {index + 1}"
            sources.append(
                {
                    "source_name": name,
                    "important_products": [],
                    "important_product_records": [],
                    "evidence": [],
                }
            )
        source = sources[index]
        if manual_name:
            source["source_name"] = manual_name
        if manual_value:
            source["revenue_display"] = manual_value
            source["manual_revenue_review_value"] = manual_value
        source["manual_revenue_review_status"] = "applied"
        source["extraction_method"] = append_token(source.get("extraction_method", ""), "manual_revenue_top3_gap_review")
        source["confidence"] = source.get("confidence", "") or "manual_review"
        note = override.get("manual_notes", "")
        if note:
            source.setdefault("evidence", [])
            source["evidence"] = list(source.get("evidence", [])) + [{"snippet": note, "local_text_path": ""}]
    updated["top_revenue_sources"] = sources
    updated["manual_override_status"] = append_token(
        updated.get("manual_override_status", ""),
        "manual_revenue_top3_gap_review_applied",
    )
    updated["manual_decision"] = append_token(updated.get("manual_decision", ""), "manual_revenue_top3_gap_review")
    updated["revenue_context_status"] = append_token(
        updated.get("revenue_context_status", ""),
        "manual_revenue_review_connected",
    )
    return updated


def apply_manual_revenue_quality(quality: dict[str, Any], override: dict[str, str]) -> dict[str, Any]:
    """Reflect manual revenue granularity review in quality fields."""
    if not override or not override.get("manual_revenue_granularity"):
        return quality
    updated = dict(quality or {})
    updated["revenue_granularity"] = override.get("manual_revenue_granularity", "")
    updated["qa_flags"] = list(updated.get("qa_flags", []) or []) + ["manual_revenue_top3_gap_review_connected"]
    return updated


def parse_top_revenue_source_names(value: str) -> list[str]:
    """Parse formatted '#1 Name ; #2 Name' source labels."""
    names = []
    for part in str(value or "").split(";"):
        clean = part.strip()
        if not clean:
            continue
        if clean.startswith("#") and " " in clean:
            clean = clean.split(" ", 1)[1].strip()
        if re.match(r"^(remove|exclude|delete|drop)\b", clean, flags=re.IGNORECASE):
            continue
        if clean:
            names.append(clean)
    return names


def append_token(existing: Any, token: str) -> str:
    """Append a pipe-delimited token without duplication."""
    values = [part.strip() for part in str(existing or "").split("|") if part.strip()]
    if token and token not in values:
        values.append(token)
    return " | ".join(values)


def enrich_revenue_sources_with_percent(sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Add raw/calculated revenue-share percent fields to source rows."""
    enriched = [dict(source) for source in sources or []]
    numeric_sources = [
        source
        for source in enriched
        if source.get("revenue") is not None and is_number(source.get("revenue"))
    ]
    total = sum(float(source.get("revenue")) for source in numeric_sources)
    raw_percents = [
        float(source.get("revenue_percent"))
        for source in enriched
        if source.get("revenue_percent") is not None and is_number(source.get("revenue_percent"))
    ]
    raw_percent_sum = sum(raw_percents)
    raw_percent_looks_like_share = bool(raw_percents) and raw_percent_sum <= 105.0 and all(0 <= value <= 100 for value in raw_percents)

    for source in enriched:
        raw_percent = source.get("revenue_percent_display", "") or source.get("revenue_percent", "")
        calculated = ""
        if total > 0 and source.get("revenue") is not None and is_number(source.get("revenue")):
            calculated = round(float(source.get("revenue")) / total * 100, 2)
        source["revenue_percent_raw"] = raw_percent
        source["revenue_percent_calculated"] = calculated
        if raw_percent not in {"", None} and raw_percent_looks_like_share:
            source["revenue_percent_best"] = raw_percent
            source["revenue_percent_source"] = "disclosed_or_extracted_share"
        elif calculated != "":
            source["revenue_percent_best"] = calculated
            source["revenue_percent_source"] = (
                "calculated_from_mapped_revenue_sources_raw_percent_not_share"
                if raw_percent not in {"", None}
                else "calculated_from_mapped_revenue_sources"
            )
        elif raw_percent not in {"", None}:
            source["revenue_percent_best"] = ""
            source["revenue_percent_source"] = "raw_percent_not_used_as_share"
        else:
            source["revenue_percent_best"] = ""
            source["revenue_percent_source"] = "unavailable"
    return enriched


def is_number(value: Any) -> bool:
    """Return whether value can be parsed as a number."""
    try:
        float(value)
        return True
    except (TypeError, ValueError):
        return False


def add_revenue_source_columns(row: dict[str, Any], sources: list[dict[str, Any]]) -> None:
    """Add source_1/source_2/source_3 columns."""
    sources = enrich_revenue_sources_with_percent(sources)
    for index in range(3):
        source = sources[index] if index < len(sources) else {}
        prefix = f"source_{index + 1}"
        row[f"{prefix}_name"] = source.get("source_name", "")
        row[f"{prefix}_revenue"] = source.get("revenue_display", "")
        row[f"{prefix}_percent"] = str(source.get("revenue_percent_best", "") or "")
        row[f"{prefix}_percent_raw"] = str(source.get("revenue_percent_raw", "") or "")
        row[f"{prefix}_percent_calculated"] = str(source.get("revenue_percent_calculated", "") or "")
        row[f"{prefix}_percent_source"] = source.get("revenue_percent_source", "")
        row[f"{prefix}_products"] = join_list(source.get("important_products", []))
        row[f"{prefix}_product_descriptions"] = join_list(
            product.get("product_description", "")
            for product in source.get("important_product_records", [])
            if product.get("product_description")
        )
        row[f"{prefix}_extraction_method"] = source.get("extraction_method", "")
        row[f"{prefix}_confidence"] = source.get("confidence", "")
        row[f"{prefix}_evidence_paths"] = join_list(
            evidence.get("local_text_path", "")
            for evidence in source.get("evidence", [])
            if evidence.get("local_text_path")
        )
        row[f"{prefix}_evidence_snippets"] = join_list(
            evidence.get("snippet", "")
            for evidence in source.get("evidence", [])
            if evidence.get("snippet")
        )


def build_revenue_disclosure_fields(row: dict[str, Any]) -> dict[str, str]:
    """Build productized revenue-disclosure fields for final output."""
    granularity = str(row.get("revenue_granularity", "") or "")
    product_detail = str(row.get("product_detail_level", "") or "")
    source_revenues = [
        str(row.get(f"source_{index}_revenue", "") or "")
        for index in range(1, 4)
    ]
    has_separate_revenue = any(is_disclosed_revenue_value(value) for value in source_revenues)

    if "sku" in granularity.lower():
        level = "sku_or_model_level_revenue"
        status = "sku_level_revenue_disclosed"
        note = "Revenue evidence includes SKU or model-level disclosure."
    elif granularity == "product_or_service_line":
        level = "product_or_service_line_revenue"
        status = "sku_level_revenue_not_disclosed_product_line_available"
        note = "Revenue is disclosed at product or service-line level; SKU-level revenue is not separately disclosed."
    elif granularity == "segment_or_business_line":
        level = "segment_or_business_line_revenue"
        status = "sku_level_revenue_not_disclosed_segment_only"
        note = "Filing or manual evidence discloses segment/business-line revenue; SKU-level revenue is not separately disclosed."
    elif granularity == "single_revenue_line":
        level = "company_single_revenue_line"
        status = "sku_level_revenue_not_disclosed_single_line"
        note = "Company is represented by one revenue line; product and SKU revenue are not separately disclosed."
    elif granularity.startswith("product_context_only") or not has_separate_revenue:
        level = "product_context_only_no_separate_revenue"
        status = "sku_level_revenue_not_disclosed_context_only"
        note = "Product context is mapped, but separate product revenue is not disclosed in current evidence."
    else:
        level = "mixed_or_unclear_revenue_disclosure"
        status = "sku_level_revenue_disclosure_unclear"
        note = "Revenue disclosure granularity is mixed or unclear; product/SKU revenue may require manual confirmation."

    if product_detail in {"business_line_only", "product_family"} and status == "sku_level_revenue_disclosed":
        status = "sku_level_revenue_disclosure_unclear"
        note = "Revenue disclosure mentions product detail, but final product layer is not clearly SKU/model-level."

    return {
        "revenue_disclosure_level": level,
        "sku_revenue_disclosure_status": status,
        "revenue_disclosure_note": note,
    }


def is_disclosed_revenue_value(value: str) -> bool:
    """Return whether a revenue display looks like an actual disclosed amount."""
    lowered = str(value or "").strip().lower()
    if not lowered:
        return False
    unavailable_terms = [
        "not separately disclosed",
        "not disclosed",
        "not applicable",
        "unavailable",
        "n/a",
        "none",
    ]
    if any(term in lowered for term in unavailable_terms):
        return False
    return any(char.isdigit() for char in lowered)


def build_llm_revenue_reasoning_summary_by_ticker(
    packets: list[dict[str, Any]],
    results: list[dict[str, Any]],
) -> dict[str, dict[str, str]]:
    """Build per-company LLM filing-reasoning summaries."""
    packets_by_ticker: dict[str, list[dict[str, Any]]] = {}
    for packet in packets:
        ticker = str(packet.get("ticker", "")).upper()
        if ticker:
            packets_by_ticker.setdefault(ticker, []).append(packet)

    results_by_ticker: dict[str, list[dict[str, Any]]] = {}
    for result in results:
        ticker = str(result.get("ticker", "")).upper()
        if ticker:
            results_by_ticker.setdefault(ticker, []).append(result)

    output = {}
    for ticker in sorted(set(packets_by_ticker) | set(results_by_ticker)):
        output[ticker] = summarize_llm_revenue_reasoning(
            packets_by_ticker.get(ticker, []),
            results_by_ticker.get(ticker, []),
        )
    return output


def summarize_llm_revenue_reasoning(
    packets: list[dict[str, Any]],
    results: list[dict[str, Any]],
) -> dict[str, str]:
    """Summarize LLM filing reasoning packets and executed results."""
    priority_order = {"high": 1, "medium": 2, "low": 3, "": 9}
    sorted_packets = sorted(packets, key=lambda item: (priority_order.get(item.get("priority", ""), 9), item.get("packet_id", "")))
    sorted_results = sorted(results, key=lambda item: (priority_order.get(item.get("priority", ""), 9), item.get("packet_id", "")))
    priority_summary = Counter(packet.get("priority", "") for packet in packets if packet.get("priority"))
    questions = []
    for packet in sorted_packets:
        for question in packet.get("questions", []):
            questions.append(str(question))
    top_result = sorted_results[0] if sorted_results else {}
    result_status = "executed" if sorted_results else ("packet_ready_not_executed" if packets else "")
    result_flags = []
    if packets and not sorted_results:
        result_flags.append("llm_packet_ready_not_executed")
    if top_result.get("manual_review_needed") in {"true", True}:
        result_flags.append("llm_recommends_manual_review")
    if top_result.get("evidence_gaps"):
        result_flags.append("llm_identified_evidence_gaps")
    return {
        "llm_revenue_reasoning_packet_count": str(len(packets)),
        "llm_revenue_reasoning_packet_priority": format_counter(priority_summary),
        "llm_revenue_reasoning_top_questions": " | ".join(dedupe_text(questions)[:5]),
        "llm_revenue_reasoning_result_status": result_status,
        "llm_revenue_reasoning_result_confidence": str(top_result.get("reasoning_confidence", "") or ""),
        "llm_revenue_reasoning_result_summary": top_result.get("reasoning_summary", ""),
        "llm_revenue_reasoning_result_flags": " | ".join(result_flags),
    }


def empty_llm_revenue_reasoning_summary() -> dict[str, str]:
    """Return blank LLM filing-reasoning summary columns."""
    return {
        "llm_revenue_reasoning_packet_count": "0",
        "llm_revenue_reasoning_packet_priority": "",
        "llm_revenue_reasoning_top_questions": "",
        "llm_revenue_reasoning_result_status": "",
        "llm_revenue_reasoning_result_confidence": "",
        "llm_revenue_reasoning_result_summary": "",
        "llm_revenue_reasoning_result_flags": "",
    }


def apply_smart_review_fields(rows: list[dict[str, str]]) -> None:
    """Attach consistent product-quality review priority fields to final rows."""
    scored_rows = []
    for row in rows:
        score, priority, reasons = smart_review_assessment(row)
        row["pipeline_consistency_score"] = f"{score:.1f}"
        row["smart_review_priority"] = priority
        row["smart_review_reasons"] = " | ".join(reasons)
        row["smart_review_queue_rank"] = ""
        if priority != "low":
            scored_rows.append(row)

    priority_rank = {"critical": 1, "high": 2, "medium": 3, "low": 4}
    scored_rows.sort(
        key=lambda item: (
            priority_rank.get(item.get("smart_review_priority", ""), 9),
            float(item.get("pipeline_consistency_score") or 100),
            int(item.get("rank") or 999999) if str(item.get("rank", "")).isdigit() else 999999,
            item.get("ticker", ""),
        )
    )
    for index, row in enumerate(scored_rows, start=1):
        row["smart_review_queue_rank"] = str(index)


def smart_review_assessment(row: dict[str, str]) -> tuple[float, str, list[str]]:
    """Return consistency score, priority, and reasons for one company."""
    manual_status = row.get("manual_accuracy_review_status", "")
    manual_decision = row.get("manual_accuracy_decision", "")
    manual_scope = row.get("manual_effective_scope_status", "")
    manual_severity = row.get("manual_review_severity", "")
    if manual_status == "manual_validated_keep" and row.get("second_pass_needs_followup", "").lower() in {"", "no", "n"}:
        return 98.0, "low", ["manual_validated_keep_current"]
    if manual_status == "manual_correction_required":
        priority = "critical" if manual_severity == "critical" else "high"
        score = 8.0 if manual_severity == "critical" else 45.0
        reasons = [
            f"manual_correction_required:{manual_decision}",
            f"manual_effective_scope:{manual_scope}",
        ]
        if row.get("manual_corrected_subsector_label"):
            reasons.append(f"manual_corrected_to:{row.get('manual_corrected_subsector_label')}")
        return score, priority, dedupe_text(reasons)
    if manual_status == "manual_validated_adjacent_reference":
        return 82.0, "medium", [f"manual_validated_adjacent_reference:{manual_decision}"]
    if manual_status == "manual_followup_recommended":
        return 70.0, "high", [f"manual_followup_recommended:{manual_decision}"]

    score = 100.0
    reasons = []

    def penalize(points: float, reason: str) -> None:
        nonlocal score
        score -= points
        reasons.append(reason)

    entity_count = safe_int(row.get("product_entity_count"))
    specific_count = safe_int(row.get("specific_product_entity_count"))
    model_count = safe_int(row.get("model_or_sku_entity_count"))
    entity_peer_rate = safe_float(row.get("product_entity_comparable_valid_peer_entity_rate"), 0)
    description_trace_rate = safe_float(row.get("product_entity_description_trace_coverage_rate"), 0)
    quality_score = safe_float(row.get("quality_score"), 100)

    if row.get("subsector_fit_status") in {"lane_mismatch_review", "development_stage_or_unresolved_fit"}:
        penalize(25, f"subsector_fit:{row.get('subsector_fit_status')}")
    if row.get("business_change_risk") == "high":
        penalize(18, "high_business_change_risk")
    elif row.get("business_change_risk") == "medium":
        penalize(5, "medium_business_change_risk")
    if row.get("llm_reasoning_priority") == "high":
        penalize(18, "high_llm_revenue_reasoning_priority")
    elif row.get("llm_reasoning_priority") == "medium":
        reasons.append("medium_llm_revenue_reasoning_priority")
    if entity_count == 0:
        penalize(25, "missing_product_entities")
    elif specific_count == 0:
        penalize(12, "no_specific_product_entities")
    elif model_count == 0:
        penalize(2, "no_model_or_sku_entities")
    if entity_peer_rate == 0:
        penalize(20, "no_valid_product_entity_peer")
    elif entity_peer_rate < 0.80:
        penalize(10, "low_product_entity_peer_coverage")
    if description_trace_rate < 0.80:
        penalize(8, "low_product_entity_description_trace_coverage")
    if "retrieval_only" in row.get("product_entity_comparable_review_flags", ""):
        penalize(3, "has_retrieval_only_entity_matches")
    if "broad_software_platform" in row.get("product_entity_comparable_review_flags", ""):
        penalize(8, "has_broad_software_platform_entity_matches")
    if "cross_subsector_entity_match" in row.get("product_entity_comparable_review_flags", ""):
        reasons.append("has_cross_subsector_entity_matches")
    if row.get("revenue_granularity") in {"product_context_only_no_revenue", "company_level_or_single_product_family"}:
        penalize(8, f"coarse_revenue_granularity:{row.get('revenue_granularity')}")
    if quality_score < 70:
        penalize(12, "low_quality_assessment_score")
    if (
        "llm_packet_ready_not_executed" in row.get("llm_revenue_reasoning_result_flags", "")
        and row.get("filing_reasoning_coverage_status") != "completed"
    ):
        reasons.append("llm_filing_reasoning_packet_ready")

    score = max(0.0, min(100.0, score))
    if score < 55 or any(reason.startswith("subsector_fit:") for reason in reasons):
        priority = "critical"
    elif score < 72:
        priority = "high"
    elif score < 84 and any(
        reason
        for reason in reasons
        if reason
        not in {
            "medium_llm_revenue_reasoning_priority",
            "llm_filing_reasoning_packet_ready",
            "has_cross_subsector_entity_matches",
            "no_model_or_sku_entities",
        }
    ):
        priority = "medium"
    else:
        priority = "low"
        reasons = ["no_immediate_review_needed"]
    return score, priority, dedupe_text(reasons)


def safe_int(value: Any, default: int = 0) -> int:
    """Parse an integer safely."""
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def safe_float(value: Any, default: float = 0.0) -> float:
    """Parse a float safely."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def build_nlp_summary_by_ticker(candidates: list[dict[str, Any]]) -> dict[str, dict[str, str]]:
    """Build per-company NLP comparable summaries."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for candidate in candidates:
        for side, other_side in (("anchor", "peer"), ("peer", "anchor")):
            ticker = candidate.get(f"{side}_ticker", "")
            if not ticker:
                continue
            item = dict(candidate)
            item["_side"] = side
            item["_peer_ticker"] = candidate.get(f"{other_side}_ticker", "")
            item["_peer_company_name"] = candidate.get(f"{other_side}_company_name", "")
            grouped.setdefault(ticker.upper(), []).append(item)

    return {
        ticker: summarize_nlp_items(items)
        for ticker, items in grouped.items()
    }


def summarize_nlp_items(items: list[dict[str, Any]]) -> dict[str, str]:
    """Summarize NLP candidates for one ticker."""
    deduped = best_nlp_item_by_peer(items)
    tier_lists = {tier: [] for tier in PEER_TIER_ORDER}
    top_candidates = []
    for item in sorted(deduped.values(), key=nlp_item_sort_key):
        tier = item.get("peer_tier", "")
        peer_ticker = item.get("_peer_ticker", "")
        label = f"{peer_ticker}({tier},{item.get('hybrid_score', '')},{item.get('peer_tier_source', '')})"
        if tier in tier_lists:
            tier_lists[tier].append(peer_ticker)
        top_candidates.append(label)

    return {
        "nlp_candidate_count": str(len(items)),
        "nlp_candidate_count_as_anchor": str(sum(1 for item in items if item.get("_side") == "anchor")),
        "nlp_candidate_count_as_peer": str(sum(1 for item in items if item.get("_side") == "peer")),
        "nlp_human_judged_candidate_count": str(sum(1 for item in items if item.get("human_judgment_status") == "judged")),
        "nlp_existing_rule_overlap_count": str(sum(1 for item in items if item.get("matches_existing_rule_candidate"))),
        "nlp_new_candidate_count": str(sum(1 for item in items if not item.get("matches_existing_rule_candidate"))),
        "nlp_review_required_count": str(sum(1 for item in items if item.get("review_status") == "human_review_required")),
        "nlp_top_candidates": " | ".join(top_candidates[:16]),
        "nlp_core_peer_tickers": join_list(tier_lists["core_peer"]),
        "nlp_partial_peer_tickers": join_list(tier_lists["partial_peer"]),
        "nlp_adjacent_ecosystem_tickers": join_list(tier_lists["adjacent_ecosystem"]),
        "nlp_broad_reference_tickers": join_list(tier_lists["broad_reference"]),
        "nlp_reject_tickers": join_list(tier_lists["reject"]),
    }


def best_nlp_item_by_peer(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Dedupe NLP candidates by peer ticker, keeping the strongest item."""
    output: dict[str, dict[str, Any]] = {}
    for item in items:
        peer = item.get("_peer_ticker", "")
        current = output.get(peer)
        if current is None or nlp_item_sort_key(item) < nlp_item_sort_key(current):
            output[peer] = item
    return output


def nlp_item_sort_key(item: dict[str, Any]) -> tuple[int, int, float, str]:
    """Sort human-reviewed and stronger-tier candidates first."""
    human = 0 if item.get("human_judgment_status") == "judged" else 1
    tier_rank = PEER_TIER_ORDER.get(item.get("peer_tier", ""), 9)
    score = float(item.get("hybrid_score") or 0)
    return (human, tier_rank, -score, item.get("_peer_ticker", ""))


def empty_nlp_summary() -> dict[str, str]:
    """Return blank NLP summary columns."""
    return {
        "nlp_candidate_count": "0",
        "nlp_candidate_count_as_anchor": "0",
        "nlp_candidate_count_as_peer": "0",
        "nlp_human_judged_candidate_count": "0",
        "nlp_existing_rule_overlap_count": "0",
        "nlp_new_candidate_count": "0",
        "nlp_review_required_count": "0",
        "nlp_top_candidates": "",
        "nlp_core_peer_tickers": "",
        "nlp_partial_peer_tickers": "",
        "nlp_adjacent_ecosystem_tickers": "",
        "nlp_broad_reference_tickers": "",
        "nlp_reject_tickers": "",
    }


def build_human_summary_by_ticker(company_index: dict[str, list[dict[str, Any]]]) -> dict[str, dict[str, str]]:
    """Build per-company human-validated comparable summaries."""
    return {
        ticker.upper(): summarize_human_items(items)
        for ticker, items in company_index.items()
    }


def summarize_human_items(items: list[dict[str, Any]]) -> dict[str, str]:
    """Summarize human validated peers for one ticker."""
    tiers = {tier: [] for tier in PEER_TIER_ORDER}
    notes = []
    for item in sorted(items, key=lambda value: (int(value.get("peer_tier_rank") or 9), -float(value.get("pipeline_weight") or 0), value.get("peer_ticker", ""))):
        tier = item.get("peer_tier", "")
        peer_ticker = item.get("peer_ticker", "")
        if tier in tiers:
            tiers[tier].append(peer_ticker)
        if item.get("review_reason"):
            notes.append(f"{peer_ticker}: {item.get('review_reason')}")
    return {
        "human_validated_pair_count": str(len(items)),
        "human_core_peer_tickers": join_list(tiers["core_peer"]),
        "human_partial_peer_tickers": join_list(tiers["partial_peer"]),
        "human_adjacent_ecosystem_tickers": join_list(tiers["adjacent_ecosystem"]),
        "human_broad_reference_tickers": join_list(tiers["broad_reference"]),
        "human_reject_tickers": join_list(tiers["reject"]),
        "human_top_peer_notes": " | ".join(notes[:8]),
    }


def empty_human_summary() -> dict[str, str]:
    """Return blank human summary columns."""
    return {
        "human_validated_pair_count": "0",
        "human_core_peer_tickers": "",
        "human_partial_peer_tickers": "",
        "human_adjacent_ecosystem_tickers": "",
        "human_broad_reference_tickers": "",
        "human_reject_tickers": "",
        "human_top_peer_notes": "",
    }


def build_review_flags(base: Path) -> dict[str, list[str]]:
    """Collect remaining review queue flags by ticker."""
    paths = [
        base / "review" / "revenue_product_map_review_queue.json",
        base / "review" / "revenue_product_quality_review_queue.json",
        base / "review" / "nlp_comparable_review_queue.json",
    ]
    flags: dict[str, list[str]] = {}
    for path in paths:
        if not path.exists():
            continue
        payload = load_json(path)
        for item in payload.get("items", []):
            for field in ("ticker", "anchor_ticker", "peer_ticker"):
                ticker = item.get(field)
                if ticker:
                    flags.setdefault(ticker.upper(), []).append(
                        f"{path.name}:{item.get('priority', '')}:{item.get('review_type', '') or item.get('review_status', '')}"
                    )
    return {ticker: sorted(set(values)) for ticker, values in flags.items()}


def format_top_revenue_sources(sources: list[dict[str, Any]]) -> str:
    """Format top revenue sources compactly."""
    return " ; ".join(
        " ".join(
            part
            for part in [
                f"#{source.get('rank', '')}",
                source.get("source_name", ""),
                f"({source.get('revenue_display', '')})" if source.get("revenue_display") else "",
            ]
            if part
        )
        for source in sources
    )


def profile_sort_key(profile: dict[str, Any]) -> tuple[int, str]:
    """Sort profiles by rank, then ticker."""
    rank = profile.get("rank")
    return (int(rank) if isinstance(rank, int) or str(rank).isdigit() else 999999, profile.get("ticker", ""))


def join_list(values: Any) -> str:
    """Join non-empty values with a stable delimiter."""
    output = []
    seen = set()
    for value in values or []:
        clean = " ".join(str(value or "").split())
        if clean and clean not in seen:
            seen.add(clean)
            output.append(clean)
    return " | ".join(output)


def dedupe_text(values: Any) -> list[str]:
    """Return de-duplicated compact strings in input order."""
    output = []
    seen = set()
    for value in values or []:
        clean = " ".join(str(value or "").split())
        if clean and clean not in seen:
            seen.add(clean)
            output.append(clean)
    return output


def format_counter(counter: Counter) -> str:
    """Format counter values into a compact stable summary."""
    return " | ".join(f"{key}:{value}" for key, value in sorted(counter.items()))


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
        writer.writerows(rows)


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    return argparse.ArgumentParser(description=__doc__).parse_args()


def main() -> None:
    """CLI entry point."""
    parse_args()
    payload = export_final_csvs()
    print("Final completed-subsector CSVs written.")
    for item in payload["exports"]:
        print(f"{item['subsector_code']} {item['subsector_label']}: {item['row_count']} rows -> {item['path']}")


if __name__ == "__main__":
    main()
