"""Assess quality, granularity, and subsector-fit risks for Semiconductors."""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from build_semiconductor_revenue_product_map import REVENUE_PRODUCT_MAP_JSON_PATH
from build_semiconductor_source_backed_full import FULL_OUTPUT_PATH, stable_id
from build_semiconductor_subsector_pipeline import APP_PAYLOAD_PATH, REVIEW_DIR, SEMICONDUCTOR_DIR
from icb_technology_taxonomy import BASE_DIR

OUTPUTS_DIR = SEMICONDUCTOR_DIR / "outputs"
QUALITY_JSON_PATH = OUTPUTS_DIR / "revenue_product_quality_assessment.json"
QUALITY_CSV_PATH = OUTPUTS_DIR / "revenue_product_quality_assessment.csv"
QUALITY_REVIEW_PATH = REVIEW_DIR / "revenue_product_quality_review_queue.json"
LLM_REASONING_PACKETS_PATH = OUTPUTS_DIR / "llm_revenue_reasoning_packets.json"

CSV_FIELDS = [
    "ticker",
    "company_name",
    "comparison_scope",
    "product_lane_label",
    "revenue_context_status",
    "manual_override_status",
    "subsector_fit_status",
    "revenue_granularity",
    "product_detail_level",
    "business_change_risk",
    "llm_reasoning_priority",
    "quality_score",
    "qa_flags",
    "top_revenue_sources",
    "recommended_next_action",
]

PRODUCT_SPECIFIC_TERMS = {
    "accelerator",
    "analog",
    "asic",
    "chip",
    "controller",
    "cpu",
    "dram",
    "eda",
    "ethernet",
    "euv",
    "fab",
    "flash",
    "fpga",
    "foundry",
    "gan",
    "gpu",
    "hbm",
    "ic",
    "inspection",
    "ip",
    "laser",
    "licensing",
    "lithography",
    "memory",
    "metrology",
    "microcontroller",
    "mosfet",
    "nand",
    "optical",
    "packaging",
    "phy",
    "power",
    "processor",
    "rf",
    "sensor",
    "sic",
    "soc",
    "ssd",
    "switching",
    "test",
    "wafer",
    "wireless",
}

NAMED_PRODUCT_MARKERS = [
    "3DFabric",
    "Arc",
    "Core",
    "DUV",
    "EPYC",
    "EUV",
    "GeForce",
    "Gaudi",
    "Instinct",
    "N3",
    "N5",
    "NAND",
    "RTX",
    "Radeon",
    "Ryzen",
    "Xeon",
]

CORE_SEMICONDUCTOR_LANES = {
    "analog_mixed_signal_power",
    "connectivity_rf_optical_semiconductors",
    "foundry_and_manufacturing_services",
    "memory_and_storage_semiconductors",
    "processors_and_accelerators",
    "semiconductor_products_integrated_chips",
}

ADJACENT_SEMICONDUCTOR_ECOSYSTEM_LANES = {
    "eda_and_semiconductor_ip",
    "semiconductor_manufacturing_equipment",
}


def build_quality_assessment() -> dict[str, Any]:
    """Build quality assessment artifacts for the current revenue/product map."""
    revenue_map = load_json(REVENUE_PRODUCT_MAP_JSON_PATH)
    full = load_json(FULL_OUTPUT_PATH)
    profile_by_ticker = {
        profile["ticker"].upper(): profile
        for profile in full.get("company_profiles", [])
        if profile.get("ticker")
    }

    assessments = []
    review_items = []
    llm_packets = []
    for record in revenue_map.get("company_records", []):
        profile = profile_by_ticker.get(record["ticker"], {})
        assessment = assess_record(record, profile)
        assessments.append(assessment)
        if assessment["quality_review_priority"] in {"critical", "high", "medium"}:
            review_items.append(build_review_item(assessment))
        # Build packets for every company so LLM reasoning can run as a
        # standard post-processing layer; priority still controls execution order.
        llm_packets.append(build_llm_packet(record, assessment))

    payload = {
        "assessment_id": "semiconductor_revenue_product_quality_v1",
        "status": "generated",
        "company_count": len(assessments),
        "quality_score_average": round(
            sum(item["quality_score"] for item in assessments) / len(assessments),
            1,
        )
        if assessments
        else 0,
        "subsector_fit_counts": count_values(assessments, "subsector_fit_status"),
        "revenue_granularity_counts": count_values(assessments, "revenue_granularity"),
        "product_detail_level_counts": count_values(assessments, "product_detail_level"),
        "business_change_risk_counts": count_values(assessments, "business_change_risk"),
        "llm_reasoning_priority_counts": count_values(assessments, "llm_reasoning_priority"),
        "quality_review_priority_counts": count_values(assessments, "quality_review_priority"),
        "required_review_count": sum(1 for item in assessments if item["quality_review_priority"] in {"critical", "high"}),
        "enhancement_review_count": sum(1 for item in assessments if item["quality_review_priority"] == "medium"),
        "assessments": assessments,
    }
    write_json(QUALITY_JSON_PATH, payload)
    write_csv(QUALITY_CSV_PATH, [csv_row(item) for item in assessments], CSV_FIELDS)
    write_json(QUALITY_REVIEW_PATH, {"review_count": len(review_items), "items": review_items})
    write_json(
        LLM_REASONING_PACKETS_PATH,
        {
            "packet_set_id": "semiconductor_llm_revenue_reasoning_packets_v1",
            "status": "generated_not_executed",
            "usage_note": (
                "These packets are model-agnostic inputs for a future LLM filing-reasoning layer. "
                "They preserve company context, revenue sources, product descriptions, evidence, and "
                "specific questions; no external model call is made by this pipeline step."
            ),
            "packet_count": len(llm_packets),
            "packets": llm_packets,
        },
    )
    write_augmented_app_payload(payload, review_items, llm_packets)
    return payload


def assess_record(record: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    """Assess one company record."""
    sources = record.get("top_revenue_sources", [])
    combined_context = combined_text(record, profile)
    revenue_granularity = classify_revenue_granularity(record, sources)
    product_detail_level = classify_product_detail_level(sources)
    lane_mismatch = is_lane_mismatch(record, combined_context)
    business_change_risk = classify_business_change_risk(record, profile, combined_context, lane_mismatch)
    subsector_fit_status = classify_subsector_fit(record, profile, lane_mismatch, business_change_risk)
    qa_flags = build_qa_flags(
        record,
        sources,
        revenue_granularity,
        product_detail_level,
        business_change_risk,
        subsector_fit_status,
    )
    llm_priority = classify_llm_priority(qa_flags, business_change_risk, revenue_granularity, subsector_fit_status)
    quality_score = score_quality(
        qa_flags,
        revenue_granularity,
        product_detail_level,
        business_change_risk,
        subsector_fit_status,
    )
    quality_review_priority = classify_quality_review_priority(qa_flags, llm_priority, subsector_fit_status)
    return {
        "assessment_id": stable_id("quality", record["ticker"]),
        "ticker": record["ticker"],
        "company_name": record["company_name"],
        "comparison_scope": record.get("comparison_scope", ""),
        "icb_subsector_code": profile.get("icb_subsector_code", ""),
        "icb_subsector_label": profile.get("icb_subsector_label", ""),
        "product_lane": record.get("product_lane", ""),
        "product_lane_label": record.get("product_lane_label", ""),
        "revenue_context_status": record.get("revenue_context_status", ""),
        "manual_override_status": record.get("manual_override_status", ""),
        "manual_decision": record.get("manual_decision", ""),
        "manual_notes": record.get("manual_notes", ""),
        "subsector_fit_status": subsector_fit_status,
        "revenue_granularity": revenue_granularity,
        "product_detail_level": product_detail_level,
        "business_change_risk": business_change_risk,
        "llm_reasoning_priority": llm_priority,
        "quality_review_priority": quality_review_priority,
        "quality_score": quality_score,
        "qa_flags": qa_flags,
        "top_revenue_sources": [
            {
                "source_name": source.get("source_name", ""),
                "revenue_display": source.get("revenue_display", ""),
                "revenue_percent": source.get("revenue_percent"),
                "revenue_known": source.get("revenue_known", False),
                "products": source.get("important_products", []),
                "product_descriptions": [
                    product.get("product_description", "")
                    for product in source.get("important_product_records", [])
                    if product.get("product_description")
                ],
                "extraction_method": source.get("extraction_method", ""),
            }
            for source in sources
        ],
        "recommended_next_action": recommended_action(
            qa_flags,
            llm_priority,
            revenue_granularity,
            subsector_fit_status,
        ),
    }


def classify_revenue_granularity(record: dict[str, Any], sources: list[dict[str, Any]]) -> str:
    """Classify the granularity of revenue disclosure."""
    if not sources:
        return "no_current_revenue_source"
    if not any(source.get("revenue_known") for source in sources):
        return "product_context_only_no_revenue"
    if any(is_segment_like(source.get("source_name", "")) for source in sources):
        return "segment_or_business_line"
    if len(sources) == 1:
        percent_text = str(sources[0].get("revenue_percent_display", "") or sources[0].get("revenue_percent", ""))
        if "100" in percent_text or re.search(r"\b100(?:\.0)?%?", percent_text):
            return "company_level_or_single_product_family"
        return "single_revenue_line"
    if all(is_product_specific_source(source) for source in sources):
        return "product_or_service_line"
    return "mixed_product_and_business_line"


def classify_product_detail_level(sources: list[dict[str, Any]]) -> str:
    """Classify whether products are SKU/named product, family, or generic."""
    if not sources:
        return "no_product_context"
    product_text = " | ".join(product for source in sources for product in source.get("important_products", []))
    description_text = " | ".join(
        product.get("product_description", "")
        for source in sources
        for product in source.get("important_product_records", [])
    )
    combined = f"{product_text} | {description_text}".lower()
    if not product_text:
        return "no_product_context"
    if "offerings" in combined and not any(marker.lower() in combined for marker in NAMED_PRODUCT_MARKERS):
        return "business_line_only"
    if any(marker.lower() in combined for marker in NAMED_PRODUCT_MARKERS):
        return "named_product_or_platform"
    specific_hits = sum(1 for term in PRODUCT_SPECIFIC_TERMS if term in combined)
    if specific_hits >= 2:
        return "product_family"
    return "business_line_or_generic_product"


def classify_business_change_risk(
    record: dict[str, Any],
    profile: dict[str, Any],
    context: str,
    lane_mismatch: bool,
) -> str:
    """Classify business-change risk."""
    lowered = context.lower()
    if record.get("revenue_context_status") == "manual_needs_more_research" or lane_mismatch:
        return "high"
    high_terms = [
        "business transition",
        "changed toward",
        "development-stage",
        "no target-lane revenue",
        "likely mismatched",
        "shell company",
        "strategic review",
    ]
    if any(term in lowered for term in high_terms):
        return "high"
    if record.get("product_lane") == "ai_blockchain_infrastructure_software":
        return "high"
    market_cap = profile.get("market_cap_usd_approx")
    if isinstance(market_cap, (int, float)) and market_cap and market_cap < 300_000_000:
        return "medium"
    if record.get("manual_decision") == "replace" and record.get("comparison_scope") != "primary_subsector":
        return "medium"
    return "low"


def classify_subsector_fit(
    record: dict[str, Any],
    profile: dict[str, Any],
    lane_mismatch: bool,
    business_change_risk: str,
) -> str:
    """Classify fit to Semiconductors."""
    if lane_mismatch:
        return "lane_mismatch_review"
    if record.get("revenue_context_status") == "manual_needs_more_research":
        return "development_stage_or_unresolved_fit"
    lane = record.get("product_lane", "")
    if (
        record.get("comparison_scope") == "primary_subsector"
        and profile.get("icb_subsector_code") == "10102010"
        and lane in CORE_SEMICONDUCTOR_LANES
    ):
        return "core_subsector"
    if lane in ADJACENT_SEMICONDUCTOR_ECOSYSTEM_LANES:
        return "adjacent_ecosystem_fit"
    if record.get("comparison_scope") != "primary_subsector":
        if business_change_risk == "high":
            return "adjacent_fit_review"
        return "adjacent_product_fit"
    return "core_subsector"


def build_qa_flags(
    record: dict[str, Any],
    sources: list[dict[str, Any]],
    revenue_granularity: str,
    product_detail_level: str,
    business_change_risk: str,
    subsector_fit_status: str,
) -> list[str]:
    """Build quality flags."""
    flags = []
    if not sources:
        flags.append("no_current_revenue_source")
    if revenue_granularity == "product_context_only_no_revenue":
        flags.append("revenue_not_disclosed")
    if revenue_granularity in {"segment_or_business_line", "company_level_or_single_product_family", "mixed_product_and_business_line"}:
        flags.append("aggregate_revenue_only")
    if product_detail_level in {"business_line_only", "business_line_or_generic_product"}:
        flags.append("needs_product_sku_breakdown")
    if business_change_risk == "high":
        flags.append("rapid_business_change_or_unresolved_business_model")
    if record.get("comparison_scope") != "primary_subsector":
        flags.append("adjacent_candidate")
    if subsector_fit_status in {"lane_mismatch_review", "adjacent_fit_review", "development_stage_or_unresolved_fit"}:
        flags.append(subsector_fit_status)
    if subsector_fit_status == "adjacent_ecosystem_fit":
        flags.append("adjacent_semiconductor_ecosystem")
    if record.get("manual_override_status") == "applied":
        flags.append("manual_review_applied")
    return unique_values(flags)


def classify_llm_priority(
    qa_flags: list[str],
    business_change_risk: str,
    revenue_granularity: str,
    subsector_fit_status: str,
) -> str:
    """Classify future LLM reasoning priority."""
    if subsector_fit_status in {"lane_mismatch_review", "development_stage_or_unresolved_fit"}:
        return "high"
    if business_change_risk == "high" or "no_current_revenue_source" in qa_flags:
        return "high"
    if "revenue_not_disclosed" in qa_flags:
        return "medium"
    if revenue_granularity in {"segment_or_business_line", "company_level_or_single_product_family", "mixed_product_and_business_line"}:
        return "medium"
    if "needs_product_sku_breakdown" in qa_flags:
        return "medium"
    return "low"


def score_quality(
    qa_flags: list[str],
    revenue_granularity: str,
    product_detail_level: str,
    business_change_risk: str,
    subsector_fit_status: str,
) -> int:
    """Build a compact quality score."""
    score = 100
    if "no_current_revenue_source" in qa_flags:
        score -= 35
    if "revenue_not_disclosed" in qa_flags:
        score -= 25
    if revenue_granularity == "company_level_or_single_product_family":
        score -= 12
    if revenue_granularity == "segment_or_business_line":
        score -= 8
    if revenue_granularity == "mixed_product_and_business_line":
        score -= 5
    if product_detail_level in {"business_line_only", "business_line_or_generic_product"}:
        score -= 10
    if business_change_risk == "high":
        score -= 20
    elif business_change_risk == "medium":
        score -= 8
    if subsector_fit_status == "lane_mismatch_review":
        score -= 25
    elif subsector_fit_status in {"adjacent_fit_review", "development_stage_or_unresolved_fit"}:
        score -= 15
    return max(0, min(100, score))


def classify_quality_review_priority(qa_flags: list[str], llm_priority: str, subsector_fit_status: str) -> str:
    """Classify quality review priority."""
    if subsector_fit_status == "lane_mismatch_review":
        return "critical"
    if subsector_fit_status == "development_stage_or_unresolved_fit" or "no_current_revenue_source" in qa_flags:
        return "high"
    if llm_priority == "high":
        return "high"
    if llm_priority == "medium":
        return "medium"
    return "low"


def recommended_action(
    qa_flags: list[str],
    llm_priority: str,
    revenue_granularity: str,
    subsector_fit_status: str,
) -> str:
    """Recommend next action."""
    if subsector_fit_status == "lane_mismatch_review":
        return "Review subsector fit and decide whether the company should remain as an adjacent candidate."
    if subsector_fit_status == "development_stage_or_unresolved_fit":
        return "Keep in review until target-lane revenue appears in audited filings or reliable official disclosures."
    if "revenue_not_disclosed" in qa_flags:
        return "Use LLM filing reasoning or manual review to search for source-level revenue; keep product context if none is disclosed."
    if revenue_granularity in {"segment_or_business_line", "company_level_or_single_product_family"}:
        return "Try LLM-assisted filing reasoning for product/SKU-level split; keep aggregate revenue if the filing does not disclose more detail."
    if subsector_fit_status == "adjacent_ecosystem_fit":
        return "Keep as semiconductor ecosystem context; do not treat as a pure IC peer unless product overlap is explicit."
    if llm_priority == "medium":
        return "Optional LLM pass to improve product naming and SKU detail."
    return "No immediate action; monitor on annual filing refresh."


def build_review_item(assessment: dict[str, Any]) -> dict[str, Any]:
    """Build one quality review item."""
    return {
        "review_id": stable_id("quality_review", assessment["ticker"]),
        "review_type": "revenue_product_quality_review",
        "priority": assessment["quality_review_priority"],
        "ticker": assessment["ticker"],
        "company_name": assessment["company_name"],
        "subsector_fit_status": assessment["subsector_fit_status"],
        "revenue_granularity": assessment["revenue_granularity"],
        "product_detail_level": assessment["product_detail_level"],
        "business_change_risk": assessment["business_change_risk"],
        "llm_reasoning_priority": assessment["llm_reasoning_priority"],
        "qa_flags": assessment["qa_flags"],
        "recommended_next_action": assessment["recommended_next_action"],
    }


def build_llm_packet(record: dict[str, Any], assessment: dict[str, Any]) -> dict[str, Any]:
    """Build a model-agnostic LLM reasoning packet."""
    evidence = []
    for source in record.get("top_revenue_sources", []):
        for item in source.get("evidence", [])[:2]:
            evidence.append(
                {
                    "source_name": source.get("source_name", ""),
                    "matched_term": item.get("matched_term", ""),
                    "snippet": item.get("snippet", ""),
                    "local_text_path": item.get("local_text_path", ""),
                    "source_url": item.get("source_url", "") or item.get("source_urls", ""),
                }
            )
    return {
        "packet_id": stable_id("llm_revenue_reasoning", record["ticker"]),
        "ticker": record["ticker"],
        "company_name": record["company_name"],
        "priority": assessment["llm_reasoning_priority"],
        "revenue_context_status": record.get("revenue_context_status", ""),
        "product_lane_label": record.get("product_lane_label", ""),
        "subsector_fit_status": assessment["subsector_fit_status"],
        "qa_flags": assessment["qa_flags"],
        "top_revenue_sources": assessment["top_revenue_sources"],
        "manual_notes": record.get("manual_notes", ""),
        "manual_source_urls": record.get("manual_source_urls", ""),
        "evidence": evidence,
        "questions": [
            "Does the official filing disclose product-line or SKU-level revenue beyond the current source records?",
            "Are the current revenue sources operating revenue, or are any non-operating/accounting/geography/customer rows?",
            "Does the company fit Semiconductors as a core, adjacent ecosystem, or adjacent product/service peer, or is there a lane mismatch?",
            "If better sources exist, extract the top three revenue sources with product names, descriptions, amounts/percentages, and evidence.",
        ],
    }


def write_augmented_app_payload(
    payload: dict[str, Any],
    review_items: list[dict[str, Any]],
    llm_packets: list[dict[str, Any]],
) -> None:
    """Add quality assessment summary to app payload."""
    if not APP_PAYLOAD_PATH.exists():
        return
    app_payload = load_json(APP_PAYLOAD_PATH)
    app_payload["quality_assessment"] = {
        "assessment_id": payload["assessment_id"],
        "summary": {
            "company_count": payload["company_count"],
            "quality_score_average": payload["quality_score_average"],
            "subsector_fit_counts": payload["subsector_fit_counts"],
            "revenue_granularity_counts": payload["revenue_granularity_counts"],
            "product_detail_level_counts": payload["product_detail_level_counts"],
            "business_change_risk_counts": payload["business_change_risk_counts"],
            "llm_reasoning_priority_counts": payload["llm_reasoning_priority_counts"],
            "quality_review_priority_counts": payload["quality_review_priority_counts"],
            "required_review_count": payload["required_review_count"],
            "enhancement_review_count": payload["enhancement_review_count"],
            "llm_packet_count": len(llm_packets),
            "review_count": len(review_items),
        },
        "outputs": {
            "quality_assessment": str(QUALITY_JSON_PATH.relative_to(BASE_DIR)),
            "quality_assessment_csv": str(QUALITY_CSV_PATH.relative_to(BASE_DIR)),
            "quality_review_queue": str(QUALITY_REVIEW_PATH.relative_to(BASE_DIR)),
            "llm_reasoning_packets": str(LLM_REASONING_PACKETS_PATH.relative_to(BASE_DIR)),
        },
    }
    write_json(APP_PAYLOAD_PATH, app_payload)


def is_lane_mismatch(record: dict[str, Any], context: str) -> bool:
    """Return whether manual/product context indicates a lane mismatch."""
    lowered = context.lower()
    if "lane mismatch" in lowered or "likely mismatched" in lowered:
        return True
    if record.get("product_lane") == "ai_blockchain_infrastructure_software":
        return True
    software_terms = ["tokenization", "distributed ledger", "blockchain", "software platform"]
    return record.get("product_lane", "").endswith("_software") and any(term in lowered for term in software_terms)


def is_segment_like(source_name: str) -> bool:
    """Return whether source looks like a segment/business-line disclosure."""
    lowered = source_name.lower()
    segment_terms = [
        "business",
        "business unit",
        "communications",
        "compute",
        "end market",
        "infrastructure",
        "network",
        "operating",
        "platform",
        "segment",
        "solutions",
        "systems",
    ]
    return any(term in lowered for term in segment_terms)


def is_product_specific_source(source: dict[str, Any]) -> bool:
    """Return whether a source looks product/service-line specific."""
    text = " ".join([source.get("source_name", ""), *source.get("important_products", [])]).lower()
    return any(term in text for term in PRODUCT_SPECIFIC_TERMS)


def combined_text(record: dict[str, Any], profile: dict[str, Any]) -> str:
    """Build combined text context for rules."""
    pieces = [
        record.get("company_name", ""),
        record.get("product_lane_label", ""),
        record.get("revenue_context_status", ""),
        record.get("manual_notes", ""),
        record.get("manual_source_urls", ""),
        profile.get("description", ""),
    ]
    for source in record.get("top_revenue_sources", []):
        pieces.extend(
            [
                source.get("source_name", ""),
                source.get("review_note", ""),
                " ".join(source.get("important_products", [])),
                source.get("manual_product_description", ""),
                source.get("manual_evidence_note", ""),
            ]
        )
        for product in source.get("important_product_records", []):
            pieces.extend([product.get("product_name", ""), product.get("product_description", "")])
    return " ".join(str(piece or "") for piece in pieces)


def csv_row(assessment: dict[str, Any]) -> dict[str, str]:
    """Flatten one assessment for CSV review."""
    return {
        "ticker": assessment["ticker"],
        "company_name": assessment["company_name"],
        "comparison_scope": assessment["comparison_scope"],
        "product_lane_label": assessment["product_lane_label"],
        "revenue_context_status": assessment["revenue_context_status"],
        "manual_override_status": assessment["manual_override_status"],
        "subsector_fit_status": assessment["subsector_fit_status"],
        "revenue_granularity": assessment["revenue_granularity"],
        "product_detail_level": assessment["product_detail_level"],
        "business_change_risk": assessment["business_change_risk"],
        "llm_reasoning_priority": assessment["llm_reasoning_priority"],
        "quality_score": str(assessment["quality_score"]),
        "qa_flags": " | ".join(assessment["qa_flags"]),
        "top_revenue_sources": " ; ".join(
            source.get("source_name", "")
            for source in assessment.get("top_revenue_sources", [])
        ),
        "recommended_next_action": assessment["recommended_next_action"],
    }


def count_values(records: list[dict[str, Any]], field: str) -> dict[str, int]:
    """Count field values."""
    counts: dict[str, int] = {}
    for record in records:
        value = record.get(field, "")
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items()))


def unique_values(values: list[str]) -> list[str]:
    """Return unique non-empty strings in first-seen order."""
    output = []
    seen = set()
    for value in values:
        clean = str(value or "").strip()
        if clean and clean not in seen:
            seen.add(clean)
            output.append(clean)
    return output


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write JSON with stable formatting."""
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
    parser = argparse.ArgumentParser(description=__doc__)
    return parser.parse_args()


def main() -> None:
    """CLI entry point."""
    parse_args()
    payload = build_quality_assessment()
    print("Semiconductor quality assessment written.")
    print("Company count:", payload["company_count"])
    print("Average quality score:", payload["quality_score_average"])
    print("Subsector fit:", payload["subsector_fit_counts"])
    print("Revenue granularity:", payload["revenue_granularity_counts"])
    print("LLM priority:", payload["llm_reasoning_priority_counts"])
    print("Quality review priority:", payload["quality_review_priority_counts"])
    print("Output:", str(QUALITY_JSON_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
