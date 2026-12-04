"""Import analyst review for the Computer Services subsector pipeline."""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
from collections import Counter, defaultdict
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
from semiconductor_peer_tiers import PEER_TIER_SCHEMA, count_peer_tiers, peer_tier_metadata


SUBSECTOR_CODE = "10101010"
SUBSECTOR_LABEL = "Computer Services"
DEFAULT_SOURCE_FILE = Path.home() / "Downloads" / "computer_services_initial_manual_review_completed_20260524.csv"
PROJECT_SOURCE_COPY = COMPUTER_SERVICES_DIR / "inputs" / "computer_services_initial_manual_review_completed_20260524.csv"
REVIEW_SOURCE_COPY = COMPUTER_SERVICES_DIR / "review" / "computer_services_initial_manual_review_completed_20260524.csv"

MANUAL_ACCURACY_JSON = COMPUTER_SERVICES_DIR / "outputs" / "manual_accuracy_review_registry.json"
MANUAL_ACCURACY_CSV = COMPUTER_SERVICES_DIR / "outputs" / "manual_accuracy_review_registry.csv"
SECTOR_MANUAL_ACCURACY_JSON = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "manual_accuracy_review_registry.json"
SECTOR_MANUAL_ACCURACY_CSV = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "manual_accuracy_review_registry.csv"

REVENUE_PRODUCT_OVERRIDE_JSON = COMPUTER_SERVICES_DIR / "review" / "revenue_product_manual_overrides.json"
MANUAL_REVENUE_TOP3_JSON = COMPUTER_SERVICES_DIR / "outputs" / "manual_revenue_top3_overrides.json"
MANUAL_REVENUE_TOP3_CSV = COMPUTER_SERVICES_DIR / "outputs" / "manual_revenue_top3_overrides.csv"
SECTOR_MANUAL_REVENUE_TOP3_JSON = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "manual_revenue_top3_overrides.json"
SECTOR_MANUAL_REVENUE_TOP3_CSV = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "manual_revenue_top3_overrides.csv"

MANUAL_PRODUCT_REVIEW_JSON = COMPUTER_SERVICES_DIR / "outputs" / "manual_product_review_overrides.json"
MANUAL_PRODUCT_REVIEW_CSV = COMPUTER_SERVICES_DIR / "outputs" / "manual_product_review_overrides.csv"
SECTOR_MANUAL_PRODUCT_REVIEW_JSON = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "manual_product_review_overrides.json"
SECTOR_MANUAL_PRODUCT_REVIEW_CSV = SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "manual_product_review_overrides.csv"

HUMAN_JUDGMENT_REGISTRY_JSON = COMPUTER_SERVICES_DIR / "review" / "human_judgment_registry.json"
HUMAN_JUDGMENT_REGISTRY_CSV = COMPUTER_SERVICES_DIR / "review" / "human_judgment_registry.csv"
HUMAN_VALIDATED_MAP_JSON = COMPUTER_SERVICES_DIR / "outputs" / "human_validated_comparable_map.json"
HUMAN_VALIDATED_MAP_CSV = COMPUTER_SERVICES_DIR / "outputs" / "human_validated_comparable_map.csv"
NLP_CANDIDATES_JSON = COMPUTER_SERVICES_DIR / "outputs" / "nlp_comparable_candidates.json"

SOURCE_GAP_BACKFILL_JSON = COMPUTER_SERVICES_DIR / "outputs" / "manual_source_gap_backfill_registry.json"
UNRESOLVED_REVIEW_CSV = COMPUTER_SERVICES_DIR / "review" / "computer_services_post_manual_unresolved_review_queue.csv"
IMPORT_SUMMARY_JSON = COMPUTER_SERVICES_DIR / "review" / "computer_services_manual_review_import_summary.json"

PEER_TIER_POLICY = {
    "core_peer": {
        "manual_decision": "keep",
        "final_action": "keep_product_peer",
        "include_as": "product_peer",
        "relationship_strength": "strong",
        "product_peer_eligible": True,
        "pipeline_weight": 1.0,
    },
    "partial_peer": {
        "manual_decision": "keep_but_partial",
        "final_action": "keep_partial_product_peer",
        "include_as": "partial_product_peer",
        "relationship_strength": "partial",
        "product_peer_eligible": True,
        "pipeline_weight": 0.65,
    },
    "adjacent_ecosystem": {
        "manual_decision": "reject_or_adjacent_only",
        "final_action": "keep_adjacent_reference_only",
        "include_as": "adjacent_ecosystem_reference",
        "relationship_strength": "adjacent",
        "product_peer_eligible": False,
        "pipeline_weight": 0.25,
    },
    "broad_reference": {
        "manual_decision": "reject_or_broad_only",
        "final_action": "keep_broad_reference_only",
        "include_as": "broad_market_only",
        "relationship_strength": "broad",
        "product_peer_eligible": False,
        "pipeline_weight": 0.1,
    },
    "reject": {
        "manual_decision": "reject",
        "final_action": "exclude",
        "include_as": "not_comparable",
        "relationship_strength": "none",
        "product_peer_eligible": False,
        "pipeline_weight": 0.0,
    },
    "needs_more_research": {
        "manual_decision": "needs_more_research",
        "final_action": "needs_more_research",
        "include_as": "needs_more_research",
        "relationship_strength": "unknown",
        "product_peer_eligible": False,
        "pipeline_weight": 0.0,
    },
}

FIT_ORDER = {
    "exclude": 5,
    "needs_more_research": 4,
    "adjacent": 3,
    "partial": 2,
    "core": 1,
    "": 0,
}


def import_manual_review(source_file: Path = DEFAULT_SOURCE_FILE) -> dict[str, Any]:
    """Import one completed manual review CSV into pipeline registries."""
    source_file = source_file.expanduser().resolve()
    rows = load_csv(source_file)
    PROJECT_SOURCE_COPY.parent.mkdir(parents=True, exist_ok=True)
    REVIEW_SOURCE_COPY.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source_file, PROJECT_SOURCE_COPY)
    shutil.copyfile(source_file, REVIEW_SOURCE_COPY)

    company_names = load_company_names()
    manual_accuracy_records = build_manual_accuracy_records(rows, company_names, source_file)
    write_manual_accuracy(manual_accuracy_records, source_file)

    revenue_override_records = build_revenue_product_override_records(rows, source_file)
    write_revenue_product_overrides(revenue_override_records, source_file)

    revenue_top3_records = build_manual_revenue_top3_records(rows, source_file)
    write_manual_revenue_top3(revenue_top3_records, source_file)

    product_review_records = build_manual_product_review_records(rows, company_names, source_file)
    write_manual_product_reviews(product_review_records, source_file)

    human_records = build_human_judgment_records(rows, source_file)
    write_human_judgments(human_records, source_file)

    source_gap_records = build_source_gap_records(rows, source_file)
    write_json(
        SOURCE_GAP_BACKFILL_JSON,
        {
            "registry_id": "computer_services_manual_source_gap_backfill_registry_v1",
            "status": "generated_from_initial_manual_review",
            "source_file": str(source_file),
            "generated_at": date.today().isoformat(),
            "record_count": len(source_gap_records),
            "records": source_gap_records,
        },
    )

    unresolved_rows = unresolved_review_rows(rows)
    write_csv(UNRESOLVED_REVIEW_CSV, unresolved_rows, rows[0].keys() if rows else [])

    summary = {
        "import_id": "computer_services_manual_review_import_v1",
        "status": "generated",
        "source_file": str(source_file),
        "copied_to": [str(PROJECT_SOURCE_COPY), str(REVIEW_SOURCE_COPY)],
        "source_row_count": len(rows),
        "manual_accuracy_record_count": len(manual_accuracy_records),
        "manual_accuracy_fit_counts": dict(Counter(record.get("corrected_fit_status", "") for record in manual_accuracy_records)),
        "revenue_product_override_count": len(revenue_override_records),
        "manual_revenue_top3_record_count": len(revenue_top3_records),
        "manual_product_review_record_count": len(product_review_records),
        "human_judgment_pair_count": len(human_records),
        "human_peer_tier_counts": count_peer_tiers(human_records),
        "source_gap_backfill_count": len(source_gap_records),
        "unresolved_review_row_count": len(unresolved_rows),
        "outputs": {
            "manual_accuracy_json": str(MANUAL_ACCURACY_JSON.relative_to(BASE_DIR)),
            "revenue_product_manual_overrides": str(REVENUE_PRODUCT_OVERRIDE_JSON.relative_to(BASE_DIR)),
            "manual_revenue_top3": str(MANUAL_REVENUE_TOP3_JSON.relative_to(BASE_DIR)),
            "manual_product_review_overrides": str(MANUAL_PRODUCT_REVIEW_JSON.relative_to(BASE_DIR)),
            "human_judgment_registry": str(HUMAN_JUDGMENT_REGISTRY_JSON.relative_to(BASE_DIR)),
            "human_validated_comparable_map": str(HUMAN_VALIDATED_MAP_JSON.relative_to(BASE_DIR)),
            "post_manual_unresolved_review_queue": str(UNRESOLVED_REVIEW_CSV.relative_to(BASE_DIR)),
        },
    }
    write_json(IMPORT_SUMMARY_JSON, summary)
    return summary


def build_manual_accuracy_records(
    rows: list[dict[str, str]],
    company_names: dict[str, str],
    source_file: Path,
) -> list[dict[str, str]]:
    """Build one company-fit registry record per reviewed ticker."""
    observations: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        ticker = clean_ticker(row.get("ticker"))
        if ticker:
            observations[ticker].append(anchor_observation(row))
        anchor = clean_ticker(row.get("parsed_anchor_ticker") or row.get("anchor_ticker"))
        if anchor:
            observations[anchor].append(anchor_observation(row))
        peer = clean_ticker(row.get("parsed_peer_ticker") or row.get("peer_ticker"))
        if peer:
            observations[peer].append(peer_observation(row))

    records = []
    for ticker, ticker_observations in sorted(observations.items()):
        best = best_fit_observation(ticker_observations)
        fit_status = best.get("fit_status", "")
        decision, scope, review_status, severity = manual_accuracy_policy(fit_status, best.get("follow_up_needed", ""))
        evidence_summary = best.get("evidence", "")
        notes = compact_join(
            [
                f"fit_status={fit_status}",
                f"business_lane={best.get('business_lane', '')}",
                best.get("summary", ""),
            ]
        )
        company_name = company_names.get(ticker, "")
        records.append(
            {
                "ticker": ticker,
                "company_name": company_name,
                "source_subsector_code": SUBSECTOR_CODE,
                "source_subsector_label": SUBSECTOR_LABEL,
                "source_smart_review_priority": best.get("priority", ""),
                "source_pipeline_consistency_score": "",
                "manual_accuracy_review_status": review_status,
                "manual_accuracy_decision": decision,
                "manual_effective_scope_status": scope,
                "corrected_subsector_code": SUBSECTOR_CODE if scope != "reclassify_out_of_current_subsector" else "OUT_OF_SCOPE",
                "corrected_subsector_label": SUBSECTOR_LABEL if scope != "reclassify_out_of_current_subsector" else "Out of Current Computer Services Scope",
                "corrected_fit_status": fit_status,
                "manual_confidence": best.get("confidence", ""),
                "review_severity": severity,
                "manual_evidence_summary": evidence_summary,
                "manual_issue_note": best.get("risk_flags", ""),
                "recommended_corrective_action_manual": notes,
                "source_urls": best.get("source_urls", ""),
                "source_ref_notes": f"source_file={source_file}",
                "second_pass_review_status": "computer_services_initial_manual_review_completed",
                "second_pass_change_type": decision,
                "second_pass_audit_note": notes,
                "second_pass_reviewer_confidence": best.get("confidence", ""),
                "second_pass_needs_followup": best.get("follow_up_needed", ""),
                "third_pass_audit_verdict": "reviewed",
                "third_pass_change_type": decision,
                "third_pass_final_decision": decision,
                "third_pass_final_subsector_code": SUBSECTOR_CODE if scope != "reclassify_out_of_current_subsector" else "OUT_OF_SCOPE",
                "third_pass_final_subsector_label": SUBSECTOR_LABEL if scope != "reclassify_out_of_current_subsector" else "Out of Current Computer Services Scope",
                "third_pass_final_fit_status": fit_status,
                "third_pass_audit_note": notes,
                "third_pass_confidence": best.get("confidence", ""),
                "third_pass_needs_followup": best.get("follow_up_needed", ""),
                "third_pass_reviewed_at": date.today().isoformat(),
                "source_file": str(source_file),
                "reviewed_at": date.today().isoformat(),
            }
        )
    return records


def anchor_observation(row: dict[str, str]) -> dict[str, str]:
    """Return anchor-side company-fit observation."""
    return {
        "fit_status": clean_code(row.get("manual_anchor_fit_status")),
        "business_lane": clean(row.get("manual_anchor_business_lane")),
        "evidence": clean(row.get("manual_product_service_evidence")),
        "summary": clean(row.get("manual_final_judgment_summary")),
        "source_urls": clean(row.get("manual_evidence_source_url")),
        "confidence": clean_code(row.get("manual_confidence")),
        "follow_up_needed": clean_code(row.get("manual_follow_up_needed")),
        "priority": clean_code(row.get("review_priority")),
        "risk_flags": clean(row.get("risk_flags")),
        "review_source": clean(row.get("review_source")),
    }


def peer_observation(row: dict[str, str]) -> dict[str, str]:
    """Return peer-side company-fit observation."""
    return {
        **anchor_observation(row),
        "fit_status": clean_code(row.get("manual_peer_fit_status")),
        "business_lane": clean(row.get("manual_peer_business_lane")),
    }


def best_fit_observation(observations: list[dict[str, str]]) -> dict[str, str]:
    """Choose the highest-risk company-fit observation, preferring confident rows."""
    confidence_order = {"high": 3, "medium": 2, "low": 1, "": 0}
    source_order = {"revenue_product_map": 3, "source_backed_full": 2, "nlp_comparable_retrieval": 1}
    return sorted(
        observations,
        key=lambda item: (
            FIT_ORDER.get(item.get("fit_status", ""), 0),
            source_order.get(item.get("review_source", ""), 0),
            confidence_order.get(item.get("confidence", ""), 0),
            len(item.get("evidence", "")),
        ),
        reverse=True,
    )[0]


def manual_accuracy_policy(fit_status: str, follow_up_needed: str) -> tuple[str, str, str, str]:
    """Map manual fit status to the completed-subsector universe policy."""
    if follow_up_needed in {"yes", "y", "true", "1"} or fit_status == "needs_more_research":
        return ("needs_more_research", "manual_scope_unclear", "manual_followup_recommended", "major")
    if fit_status in {"core", "partial"}:
        return ("keep_current", "current_subsector_validated", "manual_validated_keep", "ok")
    if fit_status == "adjacent":
        return (
            "downgrade_to_adjacent_product_fit",
            "current_subsector_adjacent_reference",
            "manual_validated_adjacent_reference",
            "minor",
        )
    if fit_status == "exclude":
        return ("reclassify_out_of_current_subsector", "reclassify_out_of_current_subsector", "manual_correction_required", "major")
    return ("manual_review_recorded", "manual_scope_unclear", "manual_review_recorded", "unknown")


def build_revenue_product_override_records(rows: list[dict[str, str]], source_file: Path) -> list[dict[str, Any]]:
    """Build detailed overrides consumed by revenue_product_map."""
    records = []
    for row in rows:
        if row.get("review_type") != "revenue_source_context_gap":
            continue
        ticker = clean_ticker(row.get("ticker"))
        sources = manual_sources_for_row(row, source_file)
        if not ticker or not sources:
            continue
        records.append(
            {
                "ticker": ticker,
                "company_name": clean(row.get("company_name")),
                "manual_decision": "replace",
                "source_file": str(source_file),
                "reviewed_at": date.today().isoformat(),
                "notes": clean(row.get("manual_final_judgment_summary")),
                "source_urls": clean(row.get("manual_evidence_source_url")),
                "verification_status": clean(row.get("manual_review_status")),
                "manual_confidence": clean(row.get("manual_confidence")),
                "qa_action": clean(row.get("manual_decision")),
                "manual_anchor_fit_status": clean(row.get("manual_anchor_fit_status")),
                "top_revenue_sources": sources,
            }
        )
    return records


def manual_sources_for_row(row: dict[str, str], source_file: Path) -> list[dict[str, Any]]:
    """Normalize analyst-filled source rows."""
    sources = []
    source_url = first_url(row.get("manual_evidence_source_url", ""))
    evidence_text = compact_join([row.get("manual_product_service_evidence", ""), row.get("manual_final_judgment_summary", "")])
    for index in range(1, 4):
        name = clean(row.get(f"manual_source_{index}_name"))
        metric = clean(row.get(f"manual_source_{index}_revenue_or_metric"))
        if not name and not metric:
            continue
        parsed = parse_revenue_metric(metric)
        products = manual_products(name, evidence_text, row.get("manual_anchor_business_lane", ""))
        evidence = {
            "source_id": "manual_computer_services_review",
            "local_text_path": str(source_file),
            "source_url": source_url,
            "evidence_role": "manual_revenue_product_review",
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
                "extraction_method": "manual_computer_services_revenue_backfill",
                "confidence": clean(row.get("manual_confidence")) or "manual_reviewed",
                "important_products": products,
                "important_product_records": [
                    {
                        "product_id": stable_id(row.get("ticker", ""), name, product),
                        "product_name": product,
                        "product_description": trim_sentence(
                            f"{product} is tied to {name or 'the manually reviewed source'} for {row.get('company_name', '')}. {evidence_text}",
                            280,
                        ),
                        "matched_terms": [product],
                        "evidence": [evidence],
                    }
                    for product in products
                ],
                "evidence": [evidence],
                "review_note": clean(row.get("manual_final_judgment_summary")),
            }
        )
    return sources


def build_manual_revenue_top3_records(rows: list[dict[str, str]], source_file: Path) -> list[dict[str, str]]:
    """Build top-3 revenue override table used by final CSV export."""
    records = []
    for row in rows:
        if row.get("review_type") != "revenue_source_context_gap":
            continue
        ticker = clean_ticker(row.get("ticker"))
        if not ticker:
            continue
        source_names = [
            clean(row.get(f"manual_source_{index}_name"))
            for index in range(1, 4)
            if clean(row.get(f"manual_source_{index}_name"))
        ]
        record = {
            "ticker": ticker,
            "company_name": clean(row.get("company_name")),
            "active_subsector_code": SUBSECTOR_CODE,
            "active_subsector_label": SUBSECTOR_LABEL,
            "gap_priority": clean(row.get("review_priority")),
            "gap_reasons": clean(row.get("review_reason")),
            "existing_revenue_granularity": clean(row.get("revenue_context_status")),
            "manual_revenue_granularity": classify_manual_revenue_granularity(row),
            "manual_source_1_revenue": clean(row.get("manual_source_1_revenue_or_metric")),
            "manual_source_2_revenue": clean(row.get("manual_source_2_revenue_or_metric")),
            "manual_source_3_revenue": clean(row.get("manual_source_3_revenue_or_metric")),
            "manual_source_urls": clean(row.get("manual_evidence_source_url")),
            "manual_notes": clean(row.get("manual_final_judgment_summary")),
            "top_revenue_sources": " ; ".join(f"#{index + 1} {name}" for index, name in enumerate(source_names)),
            "llm_revenue_reasoning_result_status": "",
            "llm_revenue_reasoning_result_confidence": "",
            "llm_revenue_reasoning_result_summary": "",
            "llm_revenue_reasoning_result_flags": "",
            "manual_revenue_override_status": "manual_revenue_top3_gap_review_applied",
            "source_file": str(source_file),
            "reviewed_at": date.today().isoformat(),
        }
        records.append(record)
    return records


def classify_manual_revenue_granularity(row: dict[str, str]) -> str:
    """Classify manual source granularity from source labels."""
    text = " ".join(row.get(f"manual_source_{index}_name", "") for index in range(1, 4)).lower()
    if any(term in text for term in ["segment", "business", "division", "operations"]):
        return "segment_or_business_line"
    if any(term in text for term in ["product", "service", "platform", "solution", "hardware"]):
        return "product_or_service_line"
    return "mixed_product_and_business_line"


def build_manual_product_review_records(
    rows: list[dict[str, str]],
    company_names: dict[str, str],
    source_file: Path,
) -> list[dict[str, str]]:
    """Build manual product/entity additions for entity-layer extraction."""
    by_ticker: dict[str, dict[str, Any]] = {}
    for row in rows:
        tickers = [clean_ticker(row.get("ticker")), clean_ticker(row.get("parsed_anchor_ticker") or row.get("anchor_ticker"))]
        for ticker in [item for item in tickers if item]:
            entry = by_ticker.setdefault(
                ticker,
                {
                    "ticker": ticker,
                    "company_name": company_names.get(ticker, clean(row.get("company_name"))),
                    "source_subsector_code": SUBSECTOR_CODE,
                    "source_subsector_label": SUBSECTOR_LABEL,
                    "manual_product_entity_additions": [],
                    "manual_product_entity_removals": [],
                    "manual_source_urls": [],
                    "manual_reviewer_notes": [],
                    "manual_revenue_source_override": [],
                    "manual_comparable_notes": [],
                    "source_file": str(source_file),
                    "reviewed_at": date.today().isoformat(),
                },
            )
            additions = [
                clean(row.get("manual_anchor_business_lane")),
                *[clean(row.get(f"manual_source_{index}_name")) for index in range(1, 4)],
            ]
            entry["manual_product_entity_additions"].extend(item for item in additions if item)
            entry["manual_source_urls"].append(clean(row.get("manual_evidence_source_url")))
            entry["manual_reviewer_notes"].append(clean(row.get("manual_product_service_evidence")))
            entry["manual_revenue_source_override"].append(clean(row.get("manual_final_judgment_summary")))
            entry["manual_comparable_notes"].append(clean(row.get("manual_comparable_tier")))
    records = []
    for entry in by_ticker.values():
        records.append(
            {
                **{key: value for key, value in entry.items() if not isinstance(value, list)},
                "manual_product_entity_additions": " | ".join(dedupe_text(entry["manual_product_entity_additions"])),
                "manual_product_entity_removals": " | ".join(dedupe_text(entry["manual_product_entity_removals"])),
                "manual_source_urls": " | ".join(dedupe_text(entry["manual_source_urls"])),
                "manual_reviewer_notes": " | ".join(dedupe_text(entry["manual_reviewer_notes"])[:4]),
                "manual_revenue_source_override": " | ".join(dedupe_text(entry["manual_revenue_source_override"])[:4]),
                "manual_comparable_notes": " | ".join(dedupe_text(entry["manual_comparable_notes"])),
            }
        )
    return records


def build_human_judgment_records(rows: list[dict[str, str]], source_file: Path) -> list[dict[str, Any]]:
    """Build pair-level human comparable judgment registry."""
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        anchor = clean_ticker(row.get("parsed_anchor_ticker") or row.get("anchor_ticker"))
        peer = clean_ticker(row.get("parsed_peer_ticker") or row.get("peer_ticker"))
        if not anchor or not peer or anchor == peer:
            continue
        grouped[canonical_pair_key(anchor, peer)].append(row)

    records = []
    for pair_key, pair_rows in sorted(grouped.items()):
        best = best_human_pair_row(pair_rows)
        ticker_a, ticker_b = pair_key.split("-")
        tier = normalize_peer_tier(best.get("manual_comparable_tier"))
        policy = PEER_TIER_POLICY[tier]
        tier_meta = peer_tier_metadata(tier)
        records.append(
            {
                "canonical_pair_key": pair_key,
                "ticker_a": ticker_a,
                "ticker_b": ticker_b,
                "manual_decision": policy["manual_decision"],
                "source_manual_decision": clean(best.get("manual_decision")),
                "final_action": policy["final_action"],
                "include_as": policy["include_as"],
                "relationship_strength": policy["relationship_strength"],
                "peer_tier": tier_meta["peer_tier"],
                "peer_tier_rank": tier_meta["peer_tier_rank"],
                "peer_tier_label": tier_meta["peer_tier_label"],
                "product_peer_eligible": policy["product_peer_eligible"],
                "pipeline_weight": policy["pipeline_weight"],
                "review_confidence": clean(best.get("manual_confidence")),
                "product_function_comparable": "yes" if policy["product_peer_eligible"] else "no",
                "main_business_comparable": compact_join(
                    [best.get("manual_anchor_business_lane", ""), best.get("manual_peer_business_lane", "")]
                ),
                "comparability_level": tier,
                "suggested_tag": clean(best.get("manual_comparable_tier")),
                "recommended_action": clean(best.get("suggested_action")),
                "review_reason": clean(best.get("manual_final_judgment_summary")),
                "source_files": source_file.name,
                "source_rows": " | ".join(str(row.get("_source_row_num", "")) for row in pair_rows),
                "source_decisions": " | ".join(dedupe_text(row.get("manual_decision", "") for row in pair_rows)),
                "duplicate_count": len(pair_rows),
                "conflict_status": "none" if len({clean(row.get("manual_comparable_tier")) for row in pair_rows}) == 1 else "resolved_by_priority",
            }
        )
    return records


def best_human_pair_row(rows: list[dict[str, str]]) -> dict[str, str]:
    """Choose the strongest row for a duplicated ticker pair."""
    tier_rank = {"core_peer": 1, "partial_peer": 2, "adjacent_ecosystem": 3, "broad_reference": 4, "needs_more_research": 5, "reject": 6}
    confidence_rank = {"high": 1, "medium": 2, "low": 3, "": 9}
    return sorted(
        rows,
        key=lambda row: (
            tier_rank.get(normalize_peer_tier(row.get("manual_comparable_tier")), 9),
            confidence_rank.get(clean_code(row.get("manual_confidence")), 9),
            row.get("_source_row_num", ""),
        ),
    )[0]


def write_human_judgments(records: list[dict[str, Any]], source_file: Path) -> None:
    """Write human comparable registry and map."""
    payload = {
        "registry_id": "computer_services_human_comparable_judgment_registry_v1",
        "status": "generated_from_initial_manual_review",
        "source_policy": (
            "Judgments are product/service-level. Non-technology or cross-ICB peers can remain when the reviewed "
            "service, platform, or buyer problem is comparable."
        ),
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "pair_count": len(records),
        "decision_counts": dict(Counter(record["manual_decision"] for record in records)),
        "peer_tier_schema": PEER_TIER_SCHEMA,
        "peer_tier_counts": count_peer_tiers(records),
        "records": records,
    }
    write_json(HUMAN_JUDGMENT_REGISTRY_JSON, payload)
    write_csv(HUMAN_JUDGMENT_REGISTRY_CSV, records, sorted({key for record in records for key in record}))
    comparable_map = build_validated_comparable_map(records)
    payload["validated_comparable_map"] = {
        "path": str(HUMAN_VALIDATED_MAP_JSON.relative_to(BASE_DIR)),
        "pair_count": comparable_map["pair_count"],
        "peer_tier_counts": comparable_map["peer_tier_counts"],
        "product_peer_eligible_pair_count": comparable_map["product_peer_eligible_pair_count"],
    }
    write_json(HUMAN_JUDGMENT_REGISTRY_JSON, payload)


def build_validated_comparable_map(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a company-indexed human comparable map for final CSV summaries."""
    candidates_by_pair: dict[str, list[dict[str, Any]]] = defaultdict(list)
    if NLP_CANDIDATES_JSON.exists():
        for candidate in load_json(NLP_CANDIDATES_JSON).get("candidate_records", []):
            candidates_by_pair[canonical_pair_key(candidate.get("anchor_ticker", ""), candidate.get("peer_ticker", ""))].append(candidate)

    pair_records = []
    company_index: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        best = best_candidate_for_pair(candidates_by_pair.get(record["canonical_pair_key"], []))
        pair_record = {
            **record,
            "representative_candidate_id": best.get("candidate_id", ""),
            "representative_anchor_ticker": best.get("anchor_ticker", ""),
            "representative_anchor_product_name": best.get("anchor_product_name", ""),
            "representative_anchor_product_description": best.get("anchor_product_description", ""),
            "representative_peer_ticker": best.get("peer_ticker", ""),
            "representative_peer_product_name": best.get("peer_product_name", ""),
            "representative_peer_product_description": best.get("peer_product_description", ""),
            "max_hybrid_score": str(best.get("hybrid_score", "")),
            "matches_existing_rule_candidate": str(best.get("matches_existing_rule_candidate", "")),
            "taxonomy_distance_values": " | ".join(
                sorted({item.get("taxonomy_distance", "") for item in candidates_by_pair.get(record["canonical_pair_key"], []) if item.get("taxonomy_distance")})
            ),
            "risk_flags": " | ".join(
                sorted({flag for item in candidates_by_pair.get(record["canonical_pair_key"], []) for flag in item.get("risk_flags", [])})
            ),
            "comparison_basis": best.get("comparison_basis", ""),
        }
        pair_records.append(pair_record)
        for ticker in (record["ticker_a"], record["ticker_b"]):
            peer = record["ticker_b"] if ticker == record["ticker_a"] else record["ticker_a"]
            company_index[ticker].append(
                {
                    "peer_ticker": peer,
                    "manual_decision": record["manual_decision"],
                    "final_action": record["final_action"],
                    "include_as": record["include_as"],
                    "relationship_strength": record["relationship_strength"],
                    "peer_tier": record["peer_tier"],
                    "peer_tier_rank": record["peer_tier_rank"],
                    "peer_tier_label": record["peer_tier_label"],
                    "product_peer_eligible": record["product_peer_eligible"],
                    "pipeline_weight": record["pipeline_weight"],
                    "review_confidence": record["review_confidence"],
                    "review_reason": record["review_reason"],
                    "representative_candidate_id": best.get("candidate_id", ""),
                }
            )
    payload = {
        "map_id": "computer_services_human_validated_comparable_map_v1",
        "status": "generated_from_human_judgment_registry",
        "peer_tier_schema": PEER_TIER_SCHEMA,
        "pair_count": len(pair_records),
        "peer_tier_counts": count_peer_tiers(pair_records),
        "product_peer_eligible_pair_count": sum(1 for record in pair_records if record["product_peer_eligible"] is True),
        "pair_records": pair_records,
        "company_index": {
            ticker: sorted(items, key=lambda item: (int(item.get("peer_tier_rank") or 9), -float(item.get("pipeline_weight") or 0), item.get("peer_ticker", "")))
            for ticker, items in sorted(company_index.items())
        },
    }
    write_json(HUMAN_VALIDATED_MAP_JSON, payload)
    write_csv(HUMAN_VALIDATED_MAP_CSV, pair_records, sorted({key for record in pair_records for key in record}))
    return payload


def best_candidate_for_pair(candidates: list[dict[str, Any]]) -> dict[str, Any]:
    """Return the strongest current NLP candidate for a reviewed pair."""
    if not candidates:
        return {}
    return sorted(candidates, key=lambda item: (-float(item.get("hybrid_score") or 0), item.get("candidate_id", "")))[0]


def build_source_gap_records(rows: list[dict[str, str]], source_file: Path) -> list[dict[str, str]]:
    """Build source URL backfill registry for missing filing rows."""
    records = []
    for row in rows:
        if row.get("review_type") != "missing_sec_filing":
            continue
        ticker = clean_ticker(row.get("ticker"))
        if not ticker:
            continue
        records.append(
            {
                "ticker": ticker,
                "source_status": clean(row.get("manual_decision")),
                "business_lane": clean(row.get("manual_anchor_business_lane")),
                "fit_status": clean(row.get("manual_anchor_fit_status")),
                "source_url": clean(row.get("manual_evidence_source_url")),
                "evidence_note": clean(row.get("manual_product_service_evidence")),
                "manual_confidence": clean(row.get("manual_confidence")),
                "source_file": str(source_file),
                "reviewed_at": date.today().isoformat(),
            }
        )
    return records


def unresolved_review_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Keep only manual rows still requiring follow-up."""
    output = []
    for row in rows:
        decision = clean_code(row.get("manual_decision"))
        if clean_code(row.get("manual_follow_up_needed")) in {"yes", "y", "true", "1"} or decision == "needs_more_research":
            output.append(row)
    return output


def write_manual_accuracy(records: list[dict[str, str]], source_file: Path) -> None:
    """Write local and sector-level manual accuracy registries."""
    payload = {
        "registry_id": "computer_services_manual_accuracy_review_registry_v1",
        "status": "generated_from_initial_manual_review",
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
    """Write overrides consumed by revenue_product_map."""
    write_json(
        REVENUE_PRODUCT_OVERRIDE_JSON,
        {
            "override_id": "computer_services_revenue_product_manual_overrides_v1",
            "status": "generated_from_initial_manual_review",
            "source_file": str(source_file),
            "generated_at": date.today().isoformat(),
            "record_count": len(records),
            "records": records,
        },
    )


def write_manual_revenue_top3(records: list[dict[str, str]], source_file: Path) -> None:
    """Write final-CSV manual revenue top-3 overrides."""
    payload = {
        "override_id": "computer_services_manual_revenue_top3_overrides_v1",
        "status": "generated_from_initial_manual_review",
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
        "status": "generated_from_initial_manual_review",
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


def load_company_names() -> dict[str, str]:
    """Load ticker -> company name from current pipeline outputs."""
    paths = [
        COMPUTER_SERVICES_DIR / "outputs" / "source_backed_full_pipeline.json",
        COMPUTER_SERVICES_DIR / "outputs" / "computer_services_pipeline.json",
    ]
    names = {}
    for path in paths:
        if not path.exists():
            continue
        payload = load_json(path)
        profiles = payload.get("company_profiles", [])
        for profile in profiles:
            ticker = clean_ticker(profile.get("ticker"))
            name = clean(profile.get("company_name") or profile.get("name"))
            if ticker and name:
                names[ticker] = name
    return names


def normalize_peer_tier(value: Any) -> str:
    """Normalize manual peer tier to the shared schema."""
    tier = clean_code(value)
    if tier in PEER_TIER_POLICY:
        return tier
    if tier in PEER_TIER_SCHEMA:
        return tier
    return "needs_more_research" if "research" in tier else "reject"


def parse_revenue_metric(value: str) -> dict[str, Any]:
    """Parse a loose analyst metric into optional numeric fields."""
    text = clean(value)
    percent_match = re.search(r"(-?\d+(?:\.\d+)?)\s*%", text)
    amount_match = re.search(r"(?<!\d)(-?\d[\d,]*(?:\.\d+)?)\s*(?:m|million|millions|b|billion|billions)?", text, re.IGNORECASE)
    unit = ""
    lowered = text.lower()
    if re.search(r"\b(b|billion|billions)\b", lowered):
        unit = "billions"
    elif re.search(r"\b(m|million|millions)\b", lowered) or "$" in text:
        unit = "millions"
    currency = "USD" if "$" in text or "usd" in lowered else ""
    return {
        "revenue": parse_number(amount_match.group(1)) if amount_match and ("$" in text or unit) else None,
        "revenue_currency": currency,
        "revenue_unit": unit,
        "revenue_percent": parse_number(percent_match.group(1)) if percent_match else None,
    }


def manual_products(source_name: str, evidence_text: str, business_lane: str) -> list[str]:
    """Build a compact product/service list from analyst source labels."""
    candidates = [source_name, business_lane]
    for separator in ["/", " / ", ",", ";", " and "]:
        candidates.extend(part.strip() for value in list(candidates) for part in str(value).split(separator))
    candidates.extend(
        phrase.strip()
        for phrase in re.split(r";|\.|\|", evidence_text)
        if 8 <= len(phrase.strip()) <= 90 and not phrase.strip().lower().startswith(("not ", "use only"))
    )
    cleaned = []
    for candidate in candidates:
        text = re.sub(r"\([^)]*\)", "", clean(candidate)).strip(" -:/")
        text = re.sub(r"\b20\d{2}\b.*$", "", text).strip(" -:/")
        if len(text) < 3:
            continue
        cleaned.append(text)
    return dedupe_text(cleaned)[:5]


def first_url(value: str) -> str:
    """Return first URL from pipe/semicolon separated text."""
    urls = re.findall(r"https?://[^\s|;]+", str(value or ""))
    return urls[0] if urls else clean(value)


def canonical_pair_key(left: str, right: str) -> str:
    """Return directionless ticker-pair key."""
    return "-".join(sorted([clean_ticker(left), clean_ticker(right)]))


def clean(value: Any) -> str:
    """Normalize a text cell."""
    return " ".join(str(value or "").replace("\n", " ").split())


def clean_code(value: Any) -> str:
    """Normalize a code-like field."""
    return clean(value).lower().replace(" ", "_").replace("-", "_")


def clean_ticker(value: Any) -> str:
    """Normalize ticker values."""
    return clean(value).upper()


def parse_number(value: Any) -> float | None:
    """Parse a formatted number."""
    try:
        return float(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return None


def compact_join(values: list[Any]) -> str:
    """Join non-empty compact values."""
    return " | ".join(dedupe_text(clean(value) for value in values if clean(value)))


def dedupe_text(values: Any) -> list[str]:
    """Deduplicate text values preserving order."""
    output = []
    seen = set()
    for value in values:
        item = clean(value)
        if not item:
            continue
        marker = item.lower()
        if marker in seen:
            continue
        seen.add(marker)
        output.append(item)
    return output


def stable_id(*parts: Any) -> str:
    """Build stable ID from text parts."""
    raw = "_".join(clean(part) for part in parts if clean(part))
    return re.sub(r"[^a-zA-Z0-9]+", "_", raw.lower()).strip("_")


def trim_sentence(value: str, max_length: int) -> str:
    """Trim long text at a readable boundary."""
    text = clean(value)
    if len(text) <= max_length:
        return text
    return text[: max_length - 1].rstrip(" ,;:-") + "."


def load_csv(path: Path) -> list[dict[str, str]]:
    """Load CSV rows and retain source row numbers."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = []
        for index, row in enumerate(csv.DictReader(handle), start=2):
            row["_source_row_num"] = str(index)
            rows.append(row)
        return rows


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


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: Any) -> None:
    """Write CSV using the provided field order."""
    fields = list(fieldnames)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows([{field: row.get(field, "") for field in fields} for row in rows])


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_file", nargs="?", type=Path, default=DEFAULT_SOURCE_FILE)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = import_manual_review(args.source_file)
    print("Computer Services manual review imported.")
    print("Source rows:", summary["source_row_count"])
    print("Manual accuracy records:", summary["manual_accuracy_record_count"])
    print("Revenue overrides:", summary["revenue_product_override_count"])
    print("Human comparable pairs:", summary["human_judgment_pair_count"])
    print("Unresolved review rows:", summary["unresolved_review_row_count"])


if __name__ == "__main__":
    main()
