"""Assess quality, granularity, and subsector-fit risks for Computer Services."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import assess_electronic_components_pipeline_quality as shared_quality
from build_computer_services_revenue_product_map import REVENUE_PRODUCT_MAP_JSON_PATH
from build_computer_services_source_backed_full import FULL_OUTPUT_PATH
from build_computer_services_subsector_pipeline import APP_PAYLOAD_PATH, COMPUTER_SERVICES_DIR, OUTPUTS_DIR, REVIEW_DIR
from icb_technology_taxonomy import BASE_DIR

QUALITY_JSON_PATH = OUTPUTS_DIR / "revenue_product_quality_assessment.json"
QUALITY_CSV_PATH = OUTPUTS_DIR / "revenue_product_quality_assessment.csv"
QUALITY_REVIEW_PATH = REVIEW_DIR / "revenue_product_quality_review_queue.json"
LLM_REASONING_PACKETS_PATH = OUTPUTS_DIR / "llm_revenue_reasoning_packets.json"

PRODUCT_SPECIFIC_TERMS = {
    "application",
    "blockchain",
    "bpo",
    "cloud",
    "colocation",
    "consulting",
    "cybersecurity",
    "data",
    "data center",
    "digital",
    "engineering",
    "fintech",
    "gpu",
    "hcm",
    "hosting",
    "infrastructure",
    "integration",
    "managed",
    "network",
    "outsourcing",
    "payment",
    "payroll",
    "platform",
    "processing",
    "security",
    "service",
    "storage",
    "support",
    "system",
    "transaction",
}

NAMED_PRODUCT_MARKERS = [
    "Cash App",
    "Clover",
    "Consulting",
    "DXC",
    "OmniMetrix",
    "Paychex Flex",
    "Red Hat",
    "Square",
    "Technology",
    "Watsonx",
]

CORE_LANES = {
    "it_consulting_and_systems_integration",
    "cloud_infrastructure_and_managed_platforms",
    "payments_transaction_and_fintech_processing",
    "business_process_and_data_processing_services",
    "cybersecurity_network_and_it_operations_services",
}

ADJACENT_LANES = {
    "dlt_crypto_and_digital_asset_infrastructure",
    "computer_services_general_review",
}


def build_quality_assessment() -> dict[str, Any]:
    """Build Computer Services quality artifacts using the shared contract."""
    configure_shared_quality()
    payload = shared_quality.build_quality_assessment()
    payload["assessment_id"] = "computer_services_revenue_product_quality_v1"
    shared_quality.write_json(QUALITY_JSON_PATH, payload)
    packets = shared_quality.load_json(LLM_REASONING_PACKETS_PATH)
    packets["packet_set_id"] = "computer_services_llm_revenue_reasoning_packets_v1"
    packets["usage_note"] = packets.get("usage_note", "").replace(
        "Electronic Components",
        "Computer Services",
    )
    shared_quality.write_json(LLM_REASONING_PACKETS_PATH, packets)
    return payload


def configure_shared_quality() -> None:
    """Point shared quality assessment at Computer Services files."""
    shared_quality.REVENUE_PRODUCT_MAP_JSON_PATH = REVENUE_PRODUCT_MAP_JSON_PATH
    shared_quality.FULL_OUTPUT_PATH = FULL_OUTPUT_PATH
    shared_quality.APP_PAYLOAD_PATH = APP_PAYLOAD_PATH
    shared_quality.OUTPUTS_DIR = OUTPUTS_DIR
    shared_quality.QUALITY_JSON_PATH = QUALITY_JSON_PATH
    shared_quality.QUALITY_CSV_PATH = QUALITY_CSV_PATH
    shared_quality.QUALITY_REVIEW_PATH = QUALITY_REVIEW_PATH
    shared_quality.LLM_REASONING_PACKETS_PATH = LLM_REASONING_PACKETS_PATH
    shared_quality.PRODUCT_SPECIFIC_TERMS = PRODUCT_SPECIFIC_TERMS
    shared_quality.NAMED_PRODUCT_MARKERS = NAMED_PRODUCT_MARKERS
    shared_quality.classify_subsector_fit = classify_subsector_fit
    shared_quality.is_lane_mismatch = is_lane_mismatch
    shared_quality.build_llm_packet = build_llm_packet


def classify_subsector_fit(
    record: dict[str, Any],
    profile: dict[str, Any],
    lane_mismatch: bool,
    business_change_risk: str,
) -> str:
    """Classify fit to Computer Services."""
    if lane_mismatch:
        return "lane_mismatch_review"
    context = shared_quality.combined_text(record, profile).lower()
    if "fit status=exclude" in context or "fit status: exclude" in context:
        return "lane_mismatch_review"
    if record.get("revenue_context_status") == "manual_needs_more_research":
        return "development_stage_or_unresolved_fit"
    lane = record.get("product_lane", "")
    if lane in CORE_LANES:
        return "core_subsector"
    if lane in ADJACENT_LANES:
        return "adjacent_fit_review" if business_change_risk != "low" else "adjacent_product_fit"
    if record.get("comparison_scope") == "primary_subsector" and profile.get("icb_subsector_code") == "10101010":
        return "core_subsector"
    return "adjacent_product_fit"


def is_lane_mismatch(record: dict[str, Any], context: str) -> bool:
    """Return whether manual/product context indicates a Computer Services mismatch."""
    lowered = context.lower()
    explicit = [
        "fit status=exclude",
        "fit status: exclude",
        "not computer services",
        "not a generic computer-services firm",
        "not computer-services",
        "not classical it consulting",
    ]
    if any(term in lowered for term in explicit):
        return True
    mismatch_terms = [
        "pure hardware",
        "cryptocurrency mining machines",
        "mining-machine",
        "consumer electronics only",
        "industrial products only",
    ]
    return any(term in lowered for term in mismatch_terms)


def build_llm_packet(record: dict[str, Any], assessment: dict[str, Any]) -> dict[str, Any]:
    """Build a model-agnostic LLM reasoning packet with Computer Services wording."""
    packet = shared_quality.__dict__["build_llm_packet_original"](record, assessment)
    packet["questions"] = [
        question.replace("Electronic Components", "Computer Services")
        for question in packet.get("questions", [])
    ]
    if len(packet.get("questions", [])) >= 3:
        packet["questions"][2] = (
            "Does the company fit Computer Services as IT consulting, systems integration, cloud/managed infrastructure, "
            "payments/transaction processing, data processing, cybersecurity/network operations, or DLT infrastructure, "
            "or is it only adjacent/reference context?"
        )
    return packet


if "build_llm_packet_original" not in shared_quality.__dict__:
    shared_quality.__dict__["build_llm_packet_original"] = shared_quality.build_llm_packet


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    return argparse.ArgumentParser(description=__doc__).parse_args()


def main() -> None:
    """CLI entry point."""
    parse_args()
    payload = build_quality_assessment()
    print("Computer Services quality assessment written.")
    print("Companies:", payload["company_count"])
    print("Average quality score:", payload["quality_score_average"])
    print("Required review count:", payload["required_review_count"])
    print("Output:", str(QUALITY_JSON_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
