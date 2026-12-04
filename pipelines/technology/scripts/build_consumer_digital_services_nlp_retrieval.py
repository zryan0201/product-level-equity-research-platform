"""Discover Consumer Digital Services comparable candidates with hybrid NLP retrieval."""

from __future__ import annotations

import argparse
from typing import Any

if __package__ in {None, ""}:
    import sys
    from pathlib import Path

    sys.path.append(str(Path(__file__).resolve().parent))

import build_electronic_components_nlp_retrieval as shared_nlp
import build_semiconductor_nlp_retrieval as nlp_base
from build_consumer_digital_services_source_backed_full import (
    FULL_OUTPUT_PATH,
    GENERIC_BUSINESS_TERMS,
    LANE_EVIDENCE_TERMS,
)
from build_consumer_digital_services_subsector_pipeline import (
    APP_PAYLOAD_PATH,
    CONSUMER_DIGITAL_SERVICES_DIR,
    OUTPUTS_DIR,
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
    "mobility_delivery_and_local_services_platforms": {
        "digital_commerce_marketplace_and_merchant_platforms",
        "travel_events_ticketing_and_experience_platforms",
    },
    "digital_commerce_marketplace_and_merchant_platforms": {
        "mobility_delivery_and_local_services_platforms",
        "advertising_marketing_data_and_creator_monetization_platforms",
    },
    "advertising_marketing_data_and_creator_monetization_platforms": {
        "digital_commerce_marketplace_and_merchant_platforms",
        "consumer_content_social_education_and_community_platforms",
    },
    "consumer_content_social_education_and_community_platforms": {
        "advertising_marketing_data_and_creator_monetization_platforms",
        "consumer_digital_enablement_and_communications_platforms",
    },
    "travel_events_ticketing_and_experience_platforms": {
        "mobility_delivery_and_local_services_platforms",
        "digital_commerce_marketplace_and_merchant_platforms",
    },
    "consumer_digital_enablement_and_communications_platforms": {
        "consumer_content_social_education_and_community_platforms",
        "advertising_marketing_data_and_creator_monetization_platforms",
    },
    "consumer_digital_services_general_review": {
        "digital_commerce_marketplace_and_merchant_platforms",
        "consumer_content_social_education_and_community_platforms",
        "advertising_marketing_data_and_creator_monetization_platforms",
    },
}


def build_nlp_comparable_discovery(top_k: int = DEFAULT_TOP_K) -> dict[str, Any]:
    """Build Consumer Digital Services NLP evidence index and comparable candidates."""
    configure_base_module()
    payload = nlp_base.build_nlp_comparable_discovery(top_k=top_k)
    payload = relabel_payload(payload)
    write_outputs(payload)
    return payload


def configure_base_module() -> None:
    """Point the shared NLP engine at Consumer Digital Services files."""
    nlp_base.FULL_OUTPUT_PATH = FULL_OUTPUT_PATH
    nlp_base.GENERIC_BUSINESS_TERMS = GENERIC_BUSINESS_TERMS
    nlp_base.LANE_EVIDENCE_TERMS = LANE_EVIDENCE_TERMS
    nlp_base.APP_PAYLOAD_PATH = APP_PAYLOAD_PATH
    nlp_base.REVIEW_DIR = REVIEW_DIR
    nlp_base.SEMICONDUCTOR_DIR = CONSUMER_DIGITAL_SERVICES_DIR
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
    """Normalize Consumer Digital Services naming after using the shared NLP engine."""
    payload["discovery_id"] = "consumer_digital_services_nlp_hybrid_comparable_discovery"
    payload["methodology"]["retrieval_model"] = (
        "Hybrid local NLP retrieval for Consumer Digital Services: word TF-IDF, char ngram TF-IDF, "
        "LSA semantic projection, tag/use-case overlap, and lane compatibility."
    )
    payload["methodology"]["human_qa_policy"] = (
        "High-confidence same-lane consumer digital candidates can be auto-kept; generic platform wording, "
        "cross-taxonomy, enterprise-software boundary cases, pure services, gaming/entertainment ambiguity, "
        "or low-score candidates remain reviewable."
    )
    revenue_context = payload.get("revenue_context", {})
    revenue_context["context_id"] = "consumer_digital_services_revenue_source_context"
    revenue_context["source_policy"] = (
        "Use revenue_product_map.json when available; it combines official filing table extraction, "
        "source-backed text extraction, and later analyst manual overrides."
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
    """Replace inherited Semiconductor flag names with Consumer Digital Services names."""
    return [
        flag.replace("adjacent_not_semiconductor_subsector", "adjacent_not_consumer_digital_services_subsector")
        for flag in flags
    ]


def relabel_text(value: str) -> str:
    """Replace inherited pipeline-label text."""
    return str(value or "").replace(
        "adjacent_not_semiconductor_subsector",
        "adjacent_not_consumer_digital_services_subsector",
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
    print("Consumer Digital Services NLP comparable discovery written.")
    print("Candidate records:", len(payload["candidate_records"]))
    print("Review items:", len(payload["review_queue"]))
    print("Output:", str(NLP_CANDIDATES_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
