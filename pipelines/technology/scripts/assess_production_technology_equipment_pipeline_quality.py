"""Assess quality, granularity, and subsector-fit risks for Production Technology Equipment."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import assess_electronic_components_pipeline_quality as shared_quality
from build_production_technology_equipment_revenue_product_map import REVENUE_PRODUCT_MAP_JSON_PATH
from build_production_technology_equipment_source_backed_full import FULL_OUTPUT_PATH
from build_production_technology_equipment_subsector_pipeline import (
    APP_PAYLOAD_PATH,
    OUTPUTS_DIR,
    REVIEW_DIR,
)
from icb_technology_taxonomy import BASE_DIR

QUALITY_JSON_PATH = OUTPUTS_DIR / "revenue_product_quality_assessment.json"
QUALITY_CSV_PATH = OUTPUTS_DIR / "revenue_product_quality_assessment.csv"
QUALITY_REVIEW_PATH = REVIEW_DIR / "revenue_product_quality_review_queue.json"
LLM_REASONING_PACKETS_PATH = OUTPUTS_DIR / "llm_revenue_reasoning_packets.json"

PRODUCT_SPECIFIC_TERMS = {
    "analyzer",
    "analyzers",
    "camera",
    "cameras",
    "coating",
    "control",
    "controls",
    "deposition",
    "etch",
    "equipment",
    "inspection",
    "instrument",
    "instruments",
    "laser",
    "lasers",
    "lithography",
    "metrology",
    "meter",
    "meters",
    "oscilloscope",
    "oscilloscopes",
    "printer",
    "printers",
    "robot",
    "robots",
    "sensor",
    "sensors",
    "software",
    "system",
    "systems",
    "test",
    "tool",
    "tools",
    "vision",
    "wafer",
}

NAMED_PRODUCT_MARKERS = [
    "DataMan",
    "DragonFly",
    "DUV",
    "EUV",
    "FDM",
    "In-Sight",
    "Magics",
    "PathWave",
    "PolyJet",
    "SAF",
    "Tektronix",
]

LANE_REVIEW_FLAGS = {"software_or_services_fit_review", "robotics_autonomous_and_simulation_review"}


def build_quality_assessment() -> dict[str, Any]:
    """Build quality assessment artifacts for the current revenue/product map."""
    configure_shared_quality()
    payload = shared_quality.build_quality_assessment()
    payload["assessment_id"] = "production_technology_equipment_revenue_product_quality_v1"
    shared_quality.write_json(QUALITY_JSON_PATH, payload)
    packets = shared_quality.load_json(LLM_REASONING_PACKETS_PATH)
    packets["packet_set_id"] = "production_technology_equipment_llm_revenue_reasoning_packets_v1"
    packets["usage_note"] = packets.get("usage_note", "").replace(
        "Electronic Components",
        "Production Technology Equipment",
    )
    shared_quality.write_json(LLM_REASONING_PACKETS_PATH, packets)
    return payload


def configure_shared_quality() -> None:
    """Point shared quality assessment at Production Technology Equipment files."""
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
    """Classify fit to Production Technology Equipment."""
    if lane_mismatch:
        return "lane_mismatch_review"
    if record.get("revenue_context_status") == "manual_needs_more_research":
        return "development_stage_or_unresolved_fit"
    if record.get("product_lane") in LANE_REVIEW_FLAGS:
        return "adjacent_fit_review"
    if record.get("comparison_scope") == "primary_subsector" and (
        profile.get("icb_subsector_code") == "10102020"
        or record.get("manual_decision", "").startswith("reclassify_to_10102020")
    ):
        return "core_subsector"
    if record.get("comparison_scope") != "primary_subsector":
        if business_change_risk == "high":
            return "adjacent_fit_review"
        return "adjacent_product_fit"
    return "core_subsector"


def is_lane_mismatch(record: dict[str, Any], context: str) -> bool:
    """Return whether manual/product context indicates a production-equipment mismatch."""
    lowered = context.lower()
    if "lane mismatch" in lowered or "likely mismatched" in lowered or "not production equipment" in lowered:
        return True
    if record.get("product_lane") == "software_or_services_fit_review":
        return True
    mismatch_terms = [
        "digital lending",
        "managed mobility",
        "cybersecurity services",
        "training simulator",
        "tourism",
        "consumer",
        "financial services",
    ]
    return any(term in lowered for term in mismatch_terms)


def build_llm_packet(record: dict[str, Any], assessment: dict[str, Any]) -> dict[str, Any]:
    """Build a model-agnostic LLM reasoning packet with Production Equipment wording."""
    packet = shared_quality.__dict__["build_llm_packet_original"](record, assessment)
    packet["questions"] = [
        question.replace("Electronic Components", "Production Technology Equipment")
        for question in packet.get("questions", [])
    ]
    packet["questions"][2] = (
        "Does the company fit Production Technology Equipment as a core high-technology production-tool peer, "
        "or is it an adjacent/out-of-scope software, services, robotics, or general industrial business?"
    )
    return packet


if "build_llm_packet_original" not in shared_quality.__dict__:
    shared_quality.__dict__["build_llm_packet_original"] = shared_quality.build_llm_packet


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    parser = argparse.ArgumentParser(description=__doc__)
    return parser.parse_args()


def main() -> None:
    parse_args()
    payload = build_quality_assessment()
    print("Production Technology Equipment quality assessment written.")
    print("Companies:", payload["company_count"])
    print("Average quality score:", payload["quality_score_average"])
    print("Required review count:", payload["required_review_count"])
    print("Output:", str(QUALITY_JSON_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
