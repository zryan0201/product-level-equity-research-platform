"""Assess quality, granularity, and subsector-fit risks for Software."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import assess_electronic_components_pipeline_quality as shared_quality
from build_software_revenue_product_map import REVENUE_PRODUCT_MAP_JSON_PATH
from build_software_source_backed_full import FULL_OUTPUT_PATH
from build_software_subsector_pipeline import APP_PAYLOAD_PATH, SOFTWARE_DIR, OUTPUTS_DIR, REVIEW_DIR
from icb_technology_taxonomy import BASE_DIR

QUALITY_JSON_PATH = OUTPUTS_DIR / "revenue_product_quality_assessment.json"
QUALITY_CSV_PATH = OUTPUTS_DIR / "revenue_product_quality_assessment.csv"
QUALITY_REVIEW_PATH = REVIEW_DIR / "revenue_product_quality_review_queue.json"
LLM_REASONING_PACKETS_PATH = OUTPUTS_DIR / "llm_revenue_reasoning_packets.json"

PRODUCT_SPECIFIC_TERMS = {
    "accounting",
    "ai",
    "analytics",
    "api",
    "application",
    "cad",
    "collaboration",
    "cloud",
    "crm",
    "cybersecurity",
    "data",
    "database",
    "devops",
    "digital",
    "eda",
    "engineering",
    "erp",
    "fintech",
    "hcm",
    "infrastructure",
    "license",
    "machine learning",
    "network",
    "observability",
    "payment",
    "platform",
    "productivity",
    "saas",
    "security",
    "service",
    "software",
    "subscription",
    "support",
    "tax",
    "transaction",
    "workflow",
}

NAMED_PRODUCT_MARKERS = [
    "Adobe",
    "Atlas",
    "AutoCAD",
    "Azure",
    "Creative Cloud",
    "Dynamics",
    "Falcon",
    "Microsoft 365",
    "MongoDB",
    "Oracle",
    "Prisma",
    "Sales Cloud",
    "ServiceNow",
    "Snowflake",
    "Windows",
]

CORE_LANES = {
    "operating_systems_productivity_and_collaboration",
    "enterprise_application_and_workflow_software",
    "database_data_analytics_and_ai_software",
    "cybersecurity_software",
    "infrastructure_cloud_network_and_devops_software",
    "fintech_tax_accounting_and_transaction_software",
    "design_engineering_and_eda_software",
}

ADJACENT_LANES = {
    "software_general_review",
}


def build_quality_assessment() -> dict[str, Any]:
    """Build Software quality artifacts using the shared contract."""
    configure_shared_quality()
    payload = shared_quality.build_quality_assessment()
    payload["assessment_id"] = "software_revenue_product_quality_v1"
    shared_quality.write_json(QUALITY_JSON_PATH, payload)
    packets = shared_quality.load_json(LLM_REASONING_PACKETS_PATH)
    packets["packet_set_id"] = "software_llm_revenue_reasoning_packets_v1"
    packets["usage_note"] = packets.get("usage_note", "").replace(
        "Electronic Components",
        "Software",
    )
    shared_quality.write_json(LLM_REASONING_PACKETS_PATH, packets)
    return payload


def configure_shared_quality() -> None:
    """Point shared quality assessment at Software files."""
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
    """Classify fit to Software."""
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
    if record.get("comparison_scope") == "primary_subsector" and profile.get("icb_subsector_code") == "10101015":
        return "core_subsector"
    return "adjacent_product_fit"


def is_lane_mismatch(record: dict[str, Any], context: str) -> bool:
    """Return whether manual/product context indicates a Software mismatch."""
    lowered = context.lower()
    explicit = [
        "fit status=exclude",
        "fit status: exclude",
        "not software",
        "not a generic computer-services firm",
        "not computer-services",
        "not core software",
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
    """Build a model-agnostic LLM reasoning packet with Software wording."""
    packet = shared_quality.__dict__["build_llm_packet_original"](record, assessment)
    packet["questions"] = [
        question.replace("Electronic Components", "Software")
        for question in packet.get("questions", [])
    ]
    if len(packet.get("questions", [])) >= 3:
        packet["questions"][2] = (
            "Does the company fit Software as application software, infrastructure/cloud software, cybersecurity, "
            "data/AI software, design/EDA software, fintech/accounting software, or only adjacent/reference context?"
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
    print("Software quality assessment written.")
    print("Companies:", payload["company_count"])
    print("Average quality score:", payload["quality_score_average"])
    print("Required review count:", payload["required_review_count"])
    print("Output:", str(QUALITY_JSON_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
