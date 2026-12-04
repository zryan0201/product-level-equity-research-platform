"""Discover Production Technology Equipment comparable candidates with hybrid NLP retrieval."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import build_electronic_components_nlp_retrieval as shared_nlp
import build_semiconductor_nlp_retrieval as nlp_base
from build_production_technology_equipment_source_backed_full import (
    FULL_OUTPUT_PATH,
    GENERIC_BUSINESS_TERMS,
    LANE_EVIDENCE_TERMS,
)
from build_production_technology_equipment_subsector_pipeline import (
    APP_PAYLOAD_PATH,
    OUTPUTS_DIR,
    PRODUCTION_TECHNOLOGY_EQUIPMENT_DIR,
    REVIEW_DIR,
)
from icb_technology_taxonomy import BASE_DIR

NLP_DISCOVERY_PATH = OUTPUTS_DIR / "nlp_comparable_discovery.json"
NLP_EVIDENCE_INDEX_PATH = OUTPUTS_DIR / "nlp_product_evidence_index.json"
NLP_CANDIDATES_PATH = OUTPUTS_DIR / "nlp_comparable_candidates.json"
REVENUE_CONTEXT_PATH = OUTPUTS_DIR / "revenue_source_context.json"
REVENUE_PRODUCT_MAP_PATH = OUTPUTS_DIR / "revenue_product_map.json"
NLP_REVIEW_QUEUE_PATH = REVIEW_DIR / "nlp_comparable_review_queue.json"
NLP_REVIEW_DECISIONS_CSV_PATH = REVIEW_DIR / "nlp_comparable_review_decisions.csv"
NLP_REVIEW_DECISIONS_JSON_PATH = REVIEW_DIR / "nlp_comparable_review_decisions.json"
HUMAN_JUDGMENT_REGISTRY_JSON_PATH = REVIEW_DIR / "human_judgment_registry.json"
HUMAN_VALIDATED_COMPARABLE_MAP_JSON_PATH = OUTPUTS_DIR / "human_validated_comparable_map.json"

DEFAULT_TOP_K = 8

RELATED_LANES = {
    "semiconductor_process_equipment": {
        "metrology_inspection_and_test_equipment",
        "electronic_test_measurement_and_design_validation",
        "photonics_laser_and_precision_motion_equipment",
    },
    "metrology_inspection_and_test_equipment": {
        "semiconductor_process_equipment",
        "electronic_test_measurement_and_design_validation",
        "machine_vision_and_factory_automation",
    },
    "electronic_test_measurement_and_design_validation": {
        "metrology_inspection_and_test_equipment",
        "semiconductor_process_equipment",
        "precision_sensing_positioning_and_control",
    },
    "photonics_laser_and_precision_motion_equipment": {
        "semiconductor_process_equipment",
        "metrology_inspection_and_test_equipment",
        "machine_vision_and_factory_automation",
    },
    "machine_vision_and_factory_automation": {
        "metrology_inspection_and_test_equipment",
        "precision_sensing_positioning_and_control",
        "robotics_autonomous_and_simulation_review",
    },
    "additive_manufacturing_and_digital_production": {
        "machine_vision_and_factory_automation",
        "precision_sensing_positioning_and_control",
        "robotics_autonomous_and_simulation_review",
    },
    "precision_sensing_positioning_and_control": {
        "electronic_test_measurement_and_design_validation",
        "metrology_inspection_and_test_equipment",
        "machine_vision_and_factory_automation",
    },
    "robotics_autonomous_and_simulation_review": {
        "machine_vision_and_factory_automation",
        "precision_sensing_positioning_and_control",
        "additive_manufacturing_and_digital_production",
    },
    "software_or_services_fit_review": {
        "additive_manufacturing_and_digital_production",
        "electronic_test_measurement_and_design_validation",
    },
    "production_technology_equipment_general_review": {
        "semiconductor_process_equipment",
        "metrology_inspection_and_test_equipment",
        "precision_sensing_positioning_and_control",
    },
}


def build_nlp_comparable_discovery(top_k: int = DEFAULT_TOP_K) -> dict[str, Any]:
    """Build Production Technology Equipment NLP evidence index and comparable candidates."""
    configure_base_module()
    payload = nlp_base.build_nlp_comparable_discovery(top_k=top_k)
    payload = relabel_payload(payload)
    write_outputs(payload)
    return payload


def configure_base_module() -> None:
    """Point the shared NLP engine at Production Technology Equipment files."""
    nlp_base.FULL_OUTPUT_PATH = FULL_OUTPUT_PATH
    nlp_base.GENERIC_BUSINESS_TERMS = GENERIC_BUSINESS_TERMS
    nlp_base.LANE_EVIDENCE_TERMS = LANE_EVIDENCE_TERMS
    nlp_base.APP_PAYLOAD_PATH = APP_PAYLOAD_PATH
    nlp_base.REVIEW_DIR = REVIEW_DIR
    nlp_base.SEMICONDUCTOR_DIR = PRODUCTION_TECHNOLOGY_EQUIPMENT_DIR
    nlp_base.OUTPUTS_DIR = OUTPUTS_DIR
    nlp_base.NLP_DISCOVERY_PATH = NLP_DISCOVERY_PATH
    nlp_base.NLP_EVIDENCE_INDEX_PATH = NLP_EVIDENCE_INDEX_PATH
    nlp_base.NLP_CANDIDATES_PATH = NLP_CANDIDATES_PATH
    nlp_base.REVENUE_CONTEXT_PATH = REVENUE_CONTEXT_PATH
    nlp_base.REVENUE_PRODUCT_MAP_PATH = REVENUE_PRODUCT_MAP_PATH
    nlp_base.NLP_REVIEW_QUEUE_PATH = NLP_REVIEW_QUEUE_PATH
    nlp_base.NLP_REVIEW_DECISIONS_CSV_PATH = NLP_REVIEW_DECISIONS_CSV_PATH
    nlp_base.NLP_REVIEW_DECISIONS_JSON_PATH = NLP_REVIEW_DECISIONS_JSON_PATH
    nlp_base.PILOT_OUTPUT_PATH = OUTPUTS_DIR / "source_backed_extraction_pilot.json"
    nlp_base.HUMAN_JUDGMENT_REGISTRY_JSON_PATH = HUMAN_JUDGMENT_REGISTRY_JSON_PATH
    nlp_base.HUMAN_VALIDATED_COMPARABLE_MAP_JSON_PATH = HUMAN_VALIDATED_COMPARABLE_MAP_JSON_PATH
    nlp_base.RELATED_LANES = RELATED_LANES
    nlp_base.best_revenue_source_for_product = shared_nlp.best_revenue_source_for_product
    nlp_base.human_peer_tier = shared_nlp.electronic_components_human_peer_tier


def relabel_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Normalize Production Technology Equipment naming after using the shared NLP engine."""
    payload["discovery_id"] = "production_technology_equipment_nlp_hybrid_comparable_discovery"
    payload["methodology"]["retrieval_model"] = (
        "Hybrid local NLP retrieval for Production Technology Equipment: word TF-IDF, char ngram TF-IDF, "
        "LSA semantic projection, tag/use-case overlap, and lane compatibility."
    )
    payload["methodology"]["human_qa_policy"] = (
        "High-confidence clean candidates can be auto-kept; software/services, robotics/general industrial, "
        "cross-taxonomy, generic-evidence, lane-mismatch, or low-score candidates remain reviewable."
    )
    revenue_context = payload.get("revenue_context", {})
    revenue_context["context_id"] = "production_technology_equipment_revenue_source_context"
    revenue_context["source_policy"] = (
        "Use revenue_product_map.json when available; it combines official filing table extraction, "
        "source-backed text extraction, and analyst manual overrides."
    )
    for product in payload.get("product_index", []):
        product["risk_flags"] = relabel_flags(product.get("risk_flags", []))
    for candidate in payload.get("candidate_records", []):
        candidate["risk_flags"] = relabel_flags(candidate.get("risk_flags", []))
        candidate["comparison_basis"] = relabel_text(candidate.get("comparison_basis", ""))
        candidate["rationale"] = [relabel_text(item) for item in candidate.get("rationale", [])]
    for item in payload.get("review_queue", []):
        item["risk_flags"] = relabel_flags(item.get("risk_flags", []))
        item["reason"] = relabel_text(item.get("reason", ""))
    return payload


def relabel_flags(flags: list[str]) -> list[str]:
    """Replace inherited Semiconductor flag names with Production Equipment names."""
    return [
        flag.replace("adjacent_not_semiconductor_subsector", "adjacent_not_production_technology_equipment_subsector")
        for flag in flags
    ]


def relabel_text(value: str) -> str:
    """Replace inherited pipeline-label text."""
    return str(value or "").replace(
        "adjacent_not_semiconductor_subsector",
        "adjacent_not_production_technology_equipment_subsector",
    )


def write_outputs(payload: dict[str, Any]) -> None:
    """Rewrite outputs after relabeling and refresh review/app payload files."""
    nlp_base.write_json(NLP_DISCOVERY_PATH, payload)
    nlp_base.write_json(REVENUE_CONTEXT_PATH, payload["revenue_context"])
    nlp_base.write_json(
        NLP_EVIDENCE_INDEX_PATH,
        {
            "evidence_documents": payload["evidence_documents"],
            "product_index": payload["product_index"],
        },
    )
    nlp_base.write_json(
        NLP_CANDIDATES_PATH,
        {
            "candidate_count": len(payload["candidate_records"]),
            "candidate_records": payload["candidate_records"],
        },
    )
    nlp_base.write_json(
        NLP_REVIEW_QUEUE_PATH,
        {
            "review_count": len(payload["review_queue"]),
            "items": payload["review_queue"],
        },
    )
    nlp_base.write_review_decisions(
        payload["candidate_records"],
        payload["review_queue"],
        payload["revenue_context"],
    )
    nlp_base.write_augmented_app_payload(payload)


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K, help="Peer candidates retained per primary anchor product.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    payload = build_nlp_comparable_discovery(top_k=args.top_k)
    print("Production Technology Equipment NLP comparable discovery written.")
    print("Candidate records:", len(payload["candidate_records"]))
    print("Review items:", len(payload["review_queue"]))
    print("Output:", str(NLP_CANDIDATES_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
