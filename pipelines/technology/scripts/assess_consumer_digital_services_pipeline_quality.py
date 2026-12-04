"""Assess quality, granularity, and subsector-fit risks for Consumer Digital Services."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import assess_electronic_components_pipeline_quality as shared_quality
from build_consumer_digital_services_revenue_product_map import REVENUE_PRODUCT_MAP_JSON_PATH
from build_consumer_digital_services_source_backed_full import FULL_OUTPUT_PATH
from build_consumer_digital_services_subsector_pipeline import APP_PAYLOAD_PATH, OUTPUTS_DIR, REVIEW_DIR
from icb_technology_taxonomy import BASE_DIR

QUALITY_JSON_PATH = OUTPUTS_DIR / "revenue_product_quality_assessment.json"
QUALITY_CSV_PATH = OUTPUTS_DIR / "revenue_product_quality_assessment.csv"
QUALITY_REVIEW_PATH = REVIEW_DIR / "revenue_product_quality_review_queue.json"
LLM_REASONING_PACKETS_PATH = OUTPUTS_DIR / "llm_revenue_reasoning_packets.json"

PRODUCT_SPECIFIC_TERMS = {
    "adtech",
    "advertising",
    "audience",
    "booking",
    "campaign",
    "commerce",
    "consumer",
    "content",
    "creator",
    "delivery",
    "digital",
    "e-commerce",
    "engagement",
    "event",
    "marketplace",
    "merchant",
    "mobility",
    "platform",
    "publisher",
    "ride",
    "social",
    "subscription",
    "travel",
    "video",
    "virtual",
}

NAMED_PRODUCT_MARKERS = [
    "Duolingo",
    "GrabFood",
    "GrabPay",
    "IntentKey",
    "PubMatic",
    "Shopify",
    "Shopify Payments",
    "Uber Eats",
    "Uber Freight",
    "Zeta",
]

CORE_LANES = {
    "mobility_delivery_and_local_services_platforms",
    "digital_commerce_marketplace_and_merchant_platforms",
    "advertising_marketing_data_and_creator_monetization_platforms",
    "consumer_content_social_education_and_community_platforms",
    "travel_events_ticketing_and_experience_platforms",
    "consumer_digital_enablement_and_communications_platforms",
}

ADJACENT_LANES = {
    "consumer_digital_services_general_review",
}


def build_quality_assessment() -> dict[str, Any]:
    """Build Consumer Digital Services quality artifacts using the shared contract."""
    configure_shared_quality()
    payload = shared_quality.build_quality_assessment()
    payload["assessment_id"] = "consumer_digital_services_revenue_product_quality_v1"
    shared_quality.write_json(QUALITY_JSON_PATH, payload)
    packets = shared_quality.load_json(LLM_REASONING_PACKETS_PATH)
    packets["packet_set_id"] = "consumer_digital_services_llm_revenue_reasoning_packets_v1"
    packets["usage_note"] = packets.get("usage_note", "").replace(
        "Electronic Components",
        "Consumer Digital Services",
    )
    shared_quality.write_json(LLM_REASONING_PACKETS_PATH, packets)
    return payload


def configure_shared_quality() -> None:
    """Point shared quality assessment at Consumer Digital Services files."""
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
    """Classify fit to Consumer Digital Services."""
    if lane_mismatch:
        return "lane_mismatch_review"
    context = shared_quality.combined_text(record, profile).lower()
    if "fit status=exclude" in context or "fit status: exclude" in context:
        return "lane_mismatch_review"
    if "do_not_use_as_core_consumer_digital_product_revenue" in context:
        return "lane_mismatch_review"
    if record.get("revenue_context_status") == "manual_needs_more_research":
        return "development_stage_or_unresolved_fit"
    lane = record.get("product_lane", "")
    if lane in CORE_LANES:
        return "core_subsector"
    if lane in ADJACENT_LANES:
        return "adjacent_fit_review" if business_change_risk != "low" else "adjacent_product_fit"
    if record.get("comparison_scope") == "primary_subsector" and profile.get("icb_subsector_code") == "10101020":
        return "core_subsector"
    return "adjacent_product_fit"


def is_lane_mismatch(record: dict[str, Any], context: str) -> bool:
    """Return whether manual/product context indicates a Consumer Digital Services mismatch."""
    lowered = context.lower()
    explicit = [
        "fit status=exclude",
        "fit status: exclude",
        "out of core consumer digital",
        "not active consumer digital",
        "not a consumer digital platform",
        "not consumer digital",
        "not active consumer display",
        "not a direct consumer digital service",
    ]
    if any(term in lowered for term in explicit):
        return True
    mismatch_terms = [
        "enterprise property management",
        "enterprise social-media management",
        "enterprise conversational ai",
        "government/commercial/vehicle-services",
        "online insurance distributor",
        "financial-services arm",
        "vr treadmill/hardware",
        "enterprise cloud/it services",
        "security services and saas",
    ]
    return any(term in lowered for term in mismatch_terms)


def build_llm_packet(record: dict[str, Any], assessment: dict[str, Any]) -> dict[str, Any]:
    """Build a model-agnostic LLM reasoning packet with Consumer Digital Services wording."""
    packet = shared_quality.__dict__["build_llm_packet_original"](record, assessment)
    packet["questions"] = [
        question.replace("Electronic Components", "Consumer Digital Services")
        for question in packet.get("questions", [])
    ]
    if len(packet.get("questions", [])) >= 3:
        packet["questions"][2] = (
            "Does the company fit Consumer Digital Services as a consumer digital platform monetized by advertising, "
            "content delivery, virtual products, marketplace/platform fees, mobility/delivery, commerce, travel/events, "
            "or related subscription/data services, or is it only adjacent/reference context?"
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
    print("Consumer Digital Services quality assessment written.")
    print("Companies:", payload["company_count"])
    print("Average quality score:", payload["quality_score_average"])
    print("Required review count:", payload["required_review_count"])
    print("Output:", str(QUALITY_JSON_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
